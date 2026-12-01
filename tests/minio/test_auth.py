import uuid
from dataclasses import replace

import pytest
from botocore.exceptions import ClientError

from clients.s3_client import S3Client

pytestmark = [pytest.mark.minio, pytest.mark.security, pytest.mark.regression]


@pytest.mark.case_id("TC-008")
@pytest.mark.parametrize("invalid_field,expected_code", [
    ("access_key", "InvalidAccessKeyId"), ("secret_key", "SignatureDoesNotMatch")],
    ids=["invalid-access", "invalid-secret"])
def test_invalid_credentials(s3_client, bucket, object_key, invalid_field, expected_code):
    s3_client.put_object(bucket, object_key, b"private-object")
    settings = replace(s3_client.settings, **{invalid_field: "invalid-" + uuid.uuid4().hex})
    invalid = S3Client(settings)
    try:
        with pytest.raises(ClientError) as error:
            invalid.get_bytes(bucket, object_key)
        assert error.value.response["Error"]["Code"] == expected_code
        assert error.value.response["ResponseMetadata"]["HTTPStatusCode"] == 403
    finally:
        invalid.close()
