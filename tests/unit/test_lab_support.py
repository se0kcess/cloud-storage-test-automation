import unittest
from unittest.mock import Mock, patch

from botocore.exceptions import ClientError, EndpointConnectionError

from tests.lab_support import BucketFactory, CleanupError, skip_reason, validate_target


def server_error(code, status=409):
    return ClientError({"Error": {"Code": code},
                        "ResponseMetadata": {"HTTPStatusCode": status}}, "UnitOnly")


class LabSupportTests(unittest.TestCase):
    def test_nonlocal_execution_is_rejected(self):
        for target in ["aws", "ec2"]:
            with self.subTest(target=target), self.assertRaises(ValueError):
                validate_target(target)

    def test_execution_policy_boundaries(self):
        self.assertIsNone(skip_reason({"unit"}, None))
        self.assertIsNotNone(skip_reason({"integration"}, None))
        self.assertIsNone(skip_reason({"integration"}, "local"))
        self.assertIsNotNone(skip_reason({"integration", "aws"}, "local", True))
        self.assertIsNotNone(skip_reason({"integration", "destructive"}, "local"))
        self.assertIsNone(skip_reason({"integration", "destructive"}, "local", True))

    def test_collision_never_adopts_existing_bucket(self):
        client, audit = Mock(), []
        client.create_bucket.side_effect = [server_error("BucketAlreadyOwnedByYou"), {}]
        factory = BucketFactory(client, audit, "unit-collision")
        with patch("tests.lab_support.candidate_name", side_effect=["existing", "created"]):
            self.assertEqual(factory.create(), "created")
        factory.cleanup()
        client.delete_bucket.assert_called_once_with("created")
        self.assertEqual(len(audit), 1)
        self.assertEqual(audit[0]["cleanup"], "PASS")

    def test_short_name_checks_existing_bucket_before_create(self):
        client = Mock()
        client.head_bucket.side_effect = [{}, server_error("404", 404)]
        factory = BucketFactory(client, [], "unit-short-name")
        with patch("tests.lab_support.candidate_name", side_effect=["old", "new"]):
            self.assertEqual(factory.create(3), "new")
        client.create_bucket.assert_called_once_with("new")

    def test_rejected_name_is_not_owned(self):
        client, audit = Mock(), []
        client.create_bucket.side_effect = server_error("InvalidBucketName", 400)
        factory = BucketFactory(client, audit, "unit-reject")
        with self.assertRaises(ClientError):
            factory.create(64)
        factory.cleanup()
        self.assertEqual(audit, [])
        client.delete_bucket.assert_not_called()

    def test_creation_timeout_is_unknown_without_blind_delete(self):
        client, audit = Mock(), []
        client.create_bucket.side_effect = EndpointConnectionError(endpoint_url="http://127.0.0.1:9000")
        factory = BucketFactory(client, audit, "unit-timeout")
        with self.assertRaises(EndpointConnectionError):
            factory.create()
        factory.cleanup()
        self.assertEqual(audit[0]["cleanup"], "UNKNOWN")
        client.delete_bucket.assert_not_called()

    def test_cleanup_does_not_delete_unregistered_objects(self):
        client, audit = Mock(), []
        factory = BucketFactory(client, audit, "unit-cleanup")
        bucket = factory.create()
        key = factory.key(bucket)
        client.delete_bucket.side_effect = server_error("BucketNotEmpty")
        with self.assertRaises(CleanupError):
            factory.cleanup()
        client.delete_object.assert_called_once_with(bucket, key)
        client.list_keys.assert_not_called()
        self.assertEqual(audit[0]["errors"], ["BucketNotEmpty"])

    def test_cleanup_failure_does_not_stop_other_owned_buckets(self):
        client, audit = Mock(), []
        factory = BucketFactory(client, audit, "unit-continue")
        first, second = factory.create(), factory.create()
        key = factory.key(first)
        client.delete_object.side_effect = server_error("AccessDenied", 403)
        with self.assertRaises(CleanupError):
            factory.cleanup()
        client.delete_object.assert_called_once_with(first, key)
        self.assertEqual(client.delete_bucket.call_args_list[0].args, (first,))
        self.assertEqual(client.delete_bucket.call_args_list[1].args, (second,))
        self.assertEqual([r["cleanup"] for r in audit], ["FAIL", "PASS"])
