"""로컬 전용: 테스트를 의도적으로 실패시킨 뒤 fixture 정리를 독립 확인한다."""

import json
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

from botocore.exceptions import ClientError

from clients.s3_client import ROOT, S3Client, S3Settings

SOURCE = '''import pytest

@pytest.mark.integration
def test_expected_failure(s3_client, bucket, object_key):
    s3_client.put_object(bucket, object_key, b"cleanup-after-failure")
    assert False, "intentional failure: verify fixture teardown"
'''


def run():
    report_path = ROOT / "reports" / f"phase04-failure-{uuid.uuid4().hex}.json"
    report_path.parent.mkdir(exist_ok=True)
    # 매번 고유 경로를 사용해 이전 실행의 성공 자료를 재사용하지 않는다.
    with tempfile.TemporaryDirectory(prefix="qa4-cleanup-") as directory:
        test = Path(directory) / "test_cleanup_probe.py"
        test.write_text(SOURCE)
        result = subprocess.run([
            sys.executable, "-m", "pytest", str(test), "-c", str(ROOT / "pytest.ini"),
            "-p", "tests.conftest", "--target", "local", "-q",
            "--lab-report", str(report_path),
            "--junitxml", str(ROOT / "reports" / "phase04-expected-failure.xml"),
        ], cwd=ROOT, capture_output=True, text=True)
    print(result.stdout)
    if result.returncode != 1:
        raise RuntimeError("의도한 테스트 실패(종료 코드 1)와 다른 결과입니다.")
    report = json.loads(report_path.read_text())
    rows = report["resources"]
    if len(rows) != 1 or rows[0]["cleanup"] != "PASS":
        raise RuntimeError("실패 후 fixture cleanup이 확인되지 않았습니다.")
    client = S3Client(S3Settings.from_env("local"))
    try:
        for row in rows:
            try:
                client.head_bucket(row["bucket"])
            except ClientError as error:
                if error.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
                    raise RuntimeError("삭제 확인에 기대하지 않은 응답") from None
            else:
                raise RuntimeError("fixture 정리 후 bucket이 남아 있습니다.")
    finally:
        client.close()
    (ROOT / "reports" / "phase04-failure-resources.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print("PASS: 의도적 테스트 실패(exit 1) 후 cleanup PASS, 독립 head 조회 404")


if __name__ == "__main__":
    run()
