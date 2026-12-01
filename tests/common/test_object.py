import pytest
from botocore.exceptions import ClientError

pytestmark = pytest.mark.regression


@pytest.mark.smoke
@pytest.mark.case_id("TC-003")
def test_object_crud(s3_client, bucket, object_key):
    payload = b"object-crud"
    s3_client.put_object(bucket, object_key, payload)
    assert object_key in s3_client.list_keys(bucket)
    assert s3_client.head_object(bucket, object_key)["ContentLength"] == len(payload)
    assert s3_client.get_bytes(bucket, object_key) == payload
    s3_client.delete_object(bucket, object_key)
    assert object_key not in s3_client.list_keys(bucket)


@pytest.mark.case_id("TC-005")
def test_missing_object(s3_client, bucket, object_key):
    with pytest.raises(ClientError) as error:
        s3_client.get_bytes(bucket, object_key)
    assert error.value.response["Error"]["Code"] == "NoSuchKey"
    assert error.value.response["ResponseMetadata"]["HTTPStatusCode"] == 404


@pytest.mark.case_id("TC-007")
def test_overwrite_returns_latest(s3_client, bucket, object_key):
    assert s3_client.sdk.get_bucket_versioning(Bucket=bucket).get("Status") is None
    s3_client.put_object(bucket, object_key, b"old")
    s3_client.put_object(bucket, object_key, b"new-content")
    assert s3_client.get_bytes(bucket, object_key) == b"new-content"
