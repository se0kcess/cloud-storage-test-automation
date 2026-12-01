"""선택한 로컬 대상에서만 실행하는 Pytest 실습 fixture와 실행 정책."""

import json
from pathlib import Path

import pytest

from clients.s3_client import ROOT, S3Client, S3Settings
from tests.lab_support import BucketFactory, CleanupError, skip_reason, validate_target

AUDIT = pytest.StashKey[list]()
DESTRUCTIVE = pytest.StashKey[bool]()


def pytest_addoption(parser):
    group = parser.getgroup("storage-lab")
    group.addoption("--target", choices=["local", "ec2", "aws"], default=None)
    group.addoption("--run-destructive", action="store_true", default=False)
    group.addoption("--disposable-endpoint", default=None)
    group.addoption("--lab-report", default="reports/phase04-resources.json")


def pytest_configure(config):
    config.stash[AUDIT] = []
    config.stash[DESTRUCTIVE] = False
    try:
        validate_target(config.getoption("target"))
        report = Path(config.getoption("lab_report"))
        report = (report if report.is_absolute() else ROOT / report).resolve()
        if not report.is_relative_to((ROOT / "reports").resolve()) or report.suffix != ".json":
            raise ValueError("자원 보고서는 reports/ 아래 JSON 파일이어야 합니다.")
        if config.getoption("run_destructive"):
            if config.getoption("target") != "local":
                raise ValueError("파괴 테스트는 --target local과 폐기 가능한 대상 지정이 필요합니다.")
            settings = S3Settings.from_env("local")
            if config.getoption("disposable_endpoint") != settings.endpoint_url:
                raise ValueError("--disposable-endpoint는 설정된 local endpoint와 정확히 같아야 합니다.")
            config.stash[DESTRUCTIVE] = True
    except (ValueError, OSError):
        raise pytest.UsageError("실행 정책 거부: 실서버는 local만 지원합니다. "
                                "파괴 실행은 정확한 --disposable-endpoint가 필요하며 "
                                "자원 보고서는 reports/ 아래 JSON이어야 합니다.") from None


def pytest_collection_modifyitems(config, items):
    for item in items:
        path = Path(item.path)
        try:
            relative = path.relative_to(ROOT / "tests")
        except ValueError:
            relative = Path()
        section = relative.parts[0] if relative.parts else ""
        if section in {"common", "minio", "aws"}:
            item.add_marker(pytest.mark.integration)
        if section in {"minio", "aws", "unit"}:
            item.add_marker(getattr(pytest.mark, section))
        markers = {marker.name for marker in item.iter_markers()}
        reason = skip_reason(markers, config.getoption("target"), config.stash[DESTRUCTIVE])
        if reason:
            item.add_marker(pytest.mark.skip(reason=reason))
        case = item.get_closest_marker("case_id")
        if case:
            item.user_properties.append(("case_id", case.args[0]))


def pytest_sessionfinish(session, exitstatus):
    audit = session.config.stash[AUDIT]
    if audit:
        path = Path(session.config.getoption("lab_report"))
        if not path.is_absolute():
            path = ROOT / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"target": session.config.getoption("target"),
                                   "pytest_exit_code": int(exitstatus), "resources": audit},
                                  ensure_ascii=False, indent=2) + "\n")


@pytest.fixture(scope="session")
def s3_client(pytestconfig):
    if pytestconfig.getoption("target") != "local":
        pytest.fail("s3_client는 --target local을 명시한 실행에서만 사용할 수 있습니다.")
    client = S3Client(S3Settings.from_env("local"))
    yield client
    client.close()


@pytest.fixture
def bucket_factory(s3_client, request):
    factory = BucketFactory(s3_client, request.config.stash[AUDIT], request.node.nodeid)
    # 자원을 만드는 자식 fixture/test보다 먼저 teardown을 등록한다.
    yield factory
    try:
        factory.cleanup()
    except CleanupError as exc:
        pytest.fail(str(exc), pytrace=False)


@pytest.fixture
def bucket(bucket_factory):
    return bucket_factory.create()


@pytest.fixture
def object_key(bucket_factory, bucket):
    return bucket_factory.key(bucket)
