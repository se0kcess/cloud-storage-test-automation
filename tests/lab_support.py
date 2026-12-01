"""실행 정책과 이번 테스트가 생성한 자원만 정리하는 보조 코드."""

import secrets
import string
import uuid

from botocore.exceptions import BotoCoreError, ClientError


def validate_target(target):
    if target not in {None, "local"}:
        raise ValueError("Phase 4 실서버 실행은 --target local만 지원합니다. EC2/AWS는 후속 승인 단계입니다.")


def skip_reason(markers, target, destructive_confirmed=False):
    if "aws" in markers:
        return "AWS 실서버 검증은 후속 단계에서 활성화합니다."
    if markers & {"integration", "minio", "destructive"} and target is None:
        return "실서버 실행에는 --target local을 명시하세요."
    if "destructive" in markers and not destructive_confirmed:
        return "파괴 테스트는 별도 실행 옵션과 폐기 가능한 endpoint 지정이 필요합니다."
    return None


def candidate_name(length=None):
    if length is None:
        return "qa4-" + uuid.uuid4().hex
    return "".join(secrets.choice(string.ascii_lowercase) for _ in range(length))


def error_code(exc):
    return exc.response["Error"]["Code"] if isinstance(exc, ClientError) else type(exc).__name__


class CleanupError(RuntimeError):
    pass


class BucketFactory:
    def __init__(self, client, audit, test_id):
        self.client = client
        self.audit = audit
        self.test_id = test_id
        self.owned = {}

    def create(self, length=None):
        for _ in range(12):
            bucket = candidate_name(length)
            # 짧은 이름은 충돌 가능성이 높아 기존 bucket을 먼저 확인한다.
            # 전용 local의 순차 실습용이며 다중 실행자의 원자적 예약을 보장하지 않는다.
            if length in {3, 4}:
                try:
                    self.client.head_bucket(bucket)
                except ClientError as exc:
                    if exc.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
                        raise
                else:
                    continue
            try:
                self.client.create_bucket(bucket)
            except ClientError as exc:
                if error_code(exc) in {"BucketAlreadyExists", "BucketAlreadyOwnedByYou"}:
                    continue  # 충돌한 기존 bucket은 소유 목록에 넣지 않는다.
                raise
            except BotoCoreError:
                self.audit.append({"test": self.test_id, "bucket": bucket,
                                   "creation": "UNKNOWN", "cleanup": "UNKNOWN"})
                raise
            record = {"test": self.test_id, "bucket": bucket,
                      "creation": "CREATED", "cleanup": "PENDING"}
            self.audit.append(record)
            self.owned[bucket] = {"keys": set(), "record": record}
            return bucket
        raise RuntimeError("이름 충돌 재시도 한도 초과. 기존 bucket은 삭제하지 않았습니다.")

    def key(self, bucket):
        key = "object-" + uuid.uuid4().hex
        self.owned[bucket]["keys"].add(key)  # 쓰기 전에 등록해 응답 유실에도 정리 시도
        return key

    def cleanup(self):
        failures = []
        for bucket, state in self.owned.items():
            errors = []
            for key in sorted(state["keys"]):
                try:
                    self.client.delete_object(bucket, key)
                except (ClientError, BotoCoreError) as exc:
                    if error_code(exc) != "NoSuchBucket":
                        errors.append(error_code(exc))
            try:
                # 다른 object나 버전을 일괄 조회/삭제하지 않는다.
                self.client.delete_bucket(bucket)
            except (ClientError, BotoCoreError) as exc:
                if error_code(exc) not in {"NoSuchBucket", "404"}:
                    errors.append(error_code(exc))
            state["record"]["cleanup"] = "FAIL" if errors else "PASS"
            if errors:
                state["record"]["errors"] = errors
                failures.append(bucket)
        if failures:
            raise CleanupError(f"cleanup 실패 {len(failures)}개 bucket: 자원 보고서 확인")
