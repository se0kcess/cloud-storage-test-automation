"""네트워크 없는 adapter 검증. AWS 실서비스 통과 증거와 구분한다."""

import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import boto3
from botocore.exceptions import ClientError
from botocore.response import StreamingBody
from botocore.stub import Stubber

from clients.s3_client import S3Client, S3Settings


class S3ClientUnitTests(unittest.TestCase):
    def adapter(self, target="aws", region="ap-northeast-2"):
        settings = S3Settings(target=target, region=region) if target == "aws" else S3Settings(
            target="local", region=region, endpoint_url="http://127.0.0.1:9000",
            access_key="unit-access", secret_key="unit-secret")
        client = S3Client(settings, session=boto3.Session(
            aws_access_key_id="unit-only", aws_secret_access_key="unit-only"))
        self.addCleanup(client.close)
        return client

    def test_minio_rejects_remote_or_embedded_credentials(self):
        for endpoint in ["https://s3.amazonaws.com", "http://192.0.2.1:9000",
                         "http://user:secret@127.0.0.1:9000", "http://127.0.0.1:9000/bucket"]:
            with self.subTest(endpoint=endpoint), self.assertRaises(ValueError):
                S3Settings(endpoint_url=endpoint, access_key="unit", secret_key="unit")

    def test_missing_minio_keys_does_not_fall_back_to_aws(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict("os.environ", {
            "AWS_ACCESS_KEY_ID": "unit-only", "AWS_SECRET_ACCESS_KEY": "unit-only"
        }, clear=True), self.assertRaises(ValueError):
            S3Settings.from_env("local", Path(directory) / "missing.env")

    def test_settings_repr_hides_minio_keys(self):
        settings = S3Settings(endpoint_url="http://localhost:9000",
                              access_key="hidden-access-value", secret_key="hidden-secret-value")
        self.assertNotIn("hidden-access-value", repr(settings))
        self.assertNotIn("hidden-secret-value", repr(settings))

    def test_ec2_does_not_silently_reuse_local_target(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict("os.environ", {}, clear=True):
            path = Path(directory) / ".env"
            path.write_text("MINIO_ROOT_USER=local-only\nMINIO_ROOT_PASSWORD=local-only\n"
                            "S3_ENDPOINT_URL=http://127.0.0.1:9000\n")
            with self.assertRaises(ValueError):
                S3Settings.from_env("ec2", path)
            with patch.dict("os.environ", {"EC2_S3_ENDPOINT_URL": "http://127.0.0.1:19000",
                "EC2_MINIO_ACCESS_KEY": "ec2-only", "EC2_MINIO_SECRET_KEY": "ec2-only"}):
                settings = S3Settings.from_env("ec2", path)
                self.assertEqual(settings.endpoint_url, "http://127.0.0.1:19000")
                self.assertEqual(settings.access_key, "ec2-only")

    def test_aws_ignores_local_env_and_uses_session_credentials(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict("os.environ", {}, clear=True):
            path = Path(directory) / ".env"
            path.write_text("MINIO_ROOT_USER=local-only\nMINIO_ROOT_PASSWORD=local-only\n")
            session = Mock()
            client = S3Client(S3Settings.from_env("aws", path), session=session)
            kwargs = session.client.call_args.kwargs
            self.assertNotIn("endpoint_url", kwargs)
            self.assertNotIn("aws_access_key_id", kwargs)
            self.assertNotIn("aws_secret_access_key", kwargs)
            self.assertTrue(kwargs["config"].ignore_configured_endpoint_urls)
            client.close()

    def test_create_bucket_region_rules(self):
        for target, region, extra in [
            ("aws", "ap-northeast-2", {"CreateBucketConfiguration": {"LocationConstraint": "ap-northeast-2"}}),
            ("aws", "us-east-1", {}), ("local", "ap-northeast-2", {}),
        ]:
            with self.subTest(target=target, region=region):
                client = self.adapter(target, region)
                with Stubber(client.sdk) as stub:
                    stub.add_response("create_bucket", {}, {"Bucket": "unit-bucket", **extra})
                    client.create_bucket("unit-bucket")
                    stub.assert_no_pending_responses()

    def test_list_keys_follows_pagination(self):
        client = self.adapter()
        with Stubber(client.sdk) as stub:
            stub.add_response("list_objects_v2", {"IsTruncated": True,
                "NextContinuationToken": "page2", "Contents": [{"Key": "first"}]}, {"Bucket": "unit-bucket"})
            stub.add_response("list_objects_v2", {"IsTruncated": False,
                "Contents": [{"Key": "second"}]}, {"Bucket": "unit-bucket", "ContinuationToken": "page2"})
            self.assertEqual(client.list_keys("unit-bucket"), ["first", "second"])
            stub.assert_no_pending_responses()

    def test_get_bytes_closes_response_stream(self):
        client = self.adapter()
        raw = io.BytesIO(b"abc")
        with Stubber(client.sdk) as stub:
            stub.add_response("get_object", {"Body": StreamingBody(raw, 3)},
                              {"Bucket": "unit-bucket", "Key": "data"})
            self.assertEqual(client.get_bytes("unit-bucket", "data"), b"abc")
            self.assertTrue(raw.closed)

    def test_nonempty_bucket_error_is_not_hidden(self):
        client = self.adapter()
        with Stubber(client.sdk) as stub:
            stub.add_client_error("delete_bucket", "BucketNotEmpty", http_status_code=409,
                                  expected_params={"Bucket": "unit-bucket"})
            with self.assertRaises(ClientError) as error:
                client.delete_bucket("unit-bucket")
            self.assertEqual(error.exception.response["Error"]["Code"], "BucketNotEmpty")


if __name__ == "__main__":
    unittest.main()
