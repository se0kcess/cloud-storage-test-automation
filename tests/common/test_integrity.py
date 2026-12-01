import hashlib

import pytest


@pytest.mark.regression
@pytest.mark.case_id("TC-004")
@pytest.mark.parametrize("size", [0, 1, 1024, 1024**2, 10 * 1024**2],
                         ids=["0B", "1B", "1KiB", "1MiB", "10MiB"])
def test_size_and_sha256(s3_client, bucket, object_key, size):
    payload = bytes(range(256)) * (size // 256) + bytes(range(size % 256))
    s3_client.put_object(bucket, object_key, payload)
    actual = s3_client.get_bytes(bucket, object_key)
    assert s3_client.head_object(bucket, object_key)["ContentLength"] == size
    assert len(actual) == size
    assert hashlib.sha256(actual).digest() == hashlib.sha256(payload).digest()
