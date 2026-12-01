import pytest
from botocore.exceptions import ClientError, ParamValidationError

pytestmark = pytest.mark.regression


@pytest.mark.smoke
@pytest.mark.case_id("TC-001")
def test_bucket_create_head_delete(s3_client, bucket):
    assert s3_client.head_bucket(bucket)["ResponseMetadata"]["HTTPStatusCode"] == 200
    s3_client.delete_bucket(bucket)
    with pytest.raises(ClientError) as error:
        s3_client.head_bucket(bucket)
    assert error.value.response["ResponseMetadata"]["HTTPStatusCode"] == 404


@pytest.mark.case_id("TC-002")
@pytest.mark.parametrize("length", [2, 3, 4, 62, 63, 64], ids=lambda n: f"length-{n}")
def test_bucket_name_length(s3_client, bucket_factory, length, request):
    if 3 <= length <= 63:
        name = bucket_factory.create(length)
        assert len(name) == length
        assert s3_client.head_bucket(name)["ResponseMetadata"]["HTTPStatusCode"] == 200
    else:
        try:
            bucket_factory.create(length)
        except ParamValidationError:
            request.node.user_properties.append(("validation_layer", "SDK"))
        except ClientError as error:
            assert error.response["Error"]["Code"] == "InvalidBucketName"
            assert error.response["ResponseMetadata"]["HTTPStatusCode"] == 400
            request.node.user_properties.append(("validation_layer", "server"))
        else:
            pytest.fail("유효하지 않은 이름 길이가 허용됐습니다. 생성 자원은 fixture가 정리합니다.")


@pytest.mark.case_id("TC-006")
def test_nonempty_bucket_is_rejected(s3_client, bucket, object_key):
    s3_client.put_object(bucket, object_key, b"keep-until-cleanup")
    with pytest.raises(ClientError) as error:
        s3_client.delete_bucket(bucket)
    assert error.value.response["Error"]["Code"] == "BucketNotEmpty"
    assert error.value.response["ResponseMetadata"]["HTTPStatusCode"] == 409
