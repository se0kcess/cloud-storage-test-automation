"""로컬 MinIO에서만 실행하는 Phase 3 CRUD 실습. python -m scripts.crud_demo"""

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from botocore.exceptions import BotoCoreError, ClientError

from clients.s3_client import S3Client, S3Settings

REPORT = Path(__file__).resolve().parents[1] / "reports" / "phase03-crud.json"


def run():
    report = {"started_at": datetime.now(timezone.utc).isoformat(), "target": "local",
              "bucket": f"phase03-{uuid.uuid4().hex}", "checks": [],
              "cleanup": "NOT_REQUIRED", "outcome": "FAIL"}
    bucket, key = report["bucket"], "sample.bin"
    client = None
    created = False
    object_may_exist = False

    def passed(label):
        report["checks"].append({"name": label, "result": "PASS"})
        print(f"PASS: {label}")

    def require(condition, label):
        if not condition:
            raise RuntimeError(label)
        passed(label)

    try:
        # CLI에 AWS 선택지를 두지 않는다. 유료 자원 생성은 이후 승인된 단계에서만 수행한다.
        client = S3Client(S3Settings.from_env("local"))
        # 생성 요청의 타임아웃은 서버 처리 여부를 단정할 수 없다.
        report["cleanup"] = "UNKNOWN"
        client.create_bucket(bucket)
        created = True
        client.head_bucket(bucket)
        passed("TC-001 bucket 생성/조회")

        payload = b"phase03-storage-qa\n" * 64
        report["payload"] = {"size": len(payload), "sha256": hashlib.sha256(payload).hexdigest()}
        object_may_exist = True
        client.put_object(bucket, key, payload)
        require(key in client.list_keys(bucket), "TC-003 업로드/목록 조회")
        downloaded = client.get_bytes(bucket, key)
        require(client.head_object(bucket, key)["ContentLength"] == len(payload)
                and len(downloaded) == len(payload)
                and hashlib.sha256(downloaded).digest() == hashlib.sha256(payload).digest(),
                "TC-004 일부 크기/SHA-256 일치")

        try:
            client.delete_bucket(bucket)
        except ClientError as exc:
            if exc.response["Error"]["Code"] != "BucketNotEmpty":
                raise
            passed("TC-006 비어 있지 않은 bucket 삭제 거부")
        else:
            raise RuntimeError("비어 있지 않은 bucket 삭제가 성공했습니다.")

        replacement = b"phase03-updated-content\n"
        report["replacement_size"] = len(replacement)
        client.put_object(bucket, key, replacement)
        require(client.get_bytes(bucket, key) == replacement, "TC-007 같은 key의 최신 데이터 조회")

        client.delete_object(bucket, key)
        object_may_exist = False
        try:
            client.get_bytes(bucket, key)
        except ClientError as exc:
            if (exc.response["Error"]["Code"] != "NoSuchKey"
                    or exc.response["ResponseMetadata"]["HTTPStatusCode"] != 404):
                raise
            passed("TC-005 삭제 후 NoSuchKey/404")
        else:
            raise RuntimeError("삭제한 object가 조회됐습니다.")
        require(client.list_keys(bucket) == [], "TC-003 삭제 후 목록 비어 있음")
        client.delete_bucket(bucket)
        created = False
        report["cleanup"] = "PASS"
        try:
            client.head_bucket(bucket)
        except ClientError as exc:
            if exc.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
                raise
            passed("TC-001 bucket 삭제 후 404")
        else:
            raise RuntimeError("삭제한 bucket이 조회됐습니다.")
        report["outcome"] = "PASS"
    except (BotoCoreError, ClientError, OSError, ValueError, RuntimeError) as exc:
        # 키/endpoint/원본 응답/예외 본문은 기록하지 않는다.
        report["error"] = {"type": type(exc).__name__}
        if isinstance(exc, ClientError):
            report["error"]["code"] = exc.response["Error"]["Code"]
        print(f"FAIL: {type(exc).__name__}; 보고서와 서버 상태를 확인하세요.")
    finally:
        if created:
            errors = []
            if object_may_exist:
                try:
                    client.delete_object(bucket, key)
                except (BotoCoreError, ClientError) as exc:
                    errors.append(type(exc).__name__)
            try:
                # 생성에 성공한 이번 bucket만 정리. 재귀 삭제나 다른 bucket 조회는 하지 않는다.
                client.delete_bucket(bucket)
            except (BotoCoreError, ClientError) as exc:
                errors.append(type(exc).__name__)
            report["cleanup"] = "FAIL" if errors else "PASS"
            if errors:
                report["cleanup_errors"] = errors
                report["outcome"] = "FAIL"
        elif client is not None and report["outcome"] == "PASS":
            report["cleanup"] = "PASS"
        if client is not None:
            client.close()
        REPORT.parent.mkdir(exist_ok=True)
        REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(f"RESULT: {report['outcome']} / cleanup={report['cleanup']}")
    return 0 if report["outcome"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(run())
