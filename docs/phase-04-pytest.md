# Phase 4 — Pytest fixture·경계값·인증·무결성 자동화

## 1. 실습 목적

Phase 3의 연속 CRUD 실습을 독립적인 테스트로 분리한다. 각 테스트가 준비 → 실행 → 판정 → 정리를 수행하도록 만들고,
실패 시에도 다른 테스트와 자원에 영향을 줄이지 않는 구조를 검증한다. CI 구성은 Phase 5에서 진행한다.

## 2. 관련 기술 개념과 동작 원리

```mermaid
flowchart LR
    CLI["명시적 --target local"] --> Policy["실행 정책 / marker 선택"]
    Policy --> Client["session fixture · S3Client"]
    Client --> Factory["function fixture · BucketFactory"]
    Factory --> Test["테스트별 bucket / 등록한 key"]
    Cases["parametrize · 이름/크기/잘못된 키"] --> Test
    Test --> Assert["응답 · 오류 코드 · SHA-256"]
    Assert --> Cleanup["성공/실패 뒤 yield teardown"]
    Cleanup --> Reports["HTML / JUnit / 자원 정리 JSON"]
```

fixture는 테스트 준비·자원 제공·종료 처리를 재사용하는 Pytest 기능이다.
이번 구현은 client를 session 범위로 재사용하지만 bucket과 key는 function 범위로 분리한다.
factory fixture가 먼저 yield한 다음 자식 fixture/test가 bucket을 생성하므로, 생성 후 자식 setup이나 assertion이 실패해도 factory teardown이 수행된다.
프로세스 강제 종료나 호스트 장애까지 정리 완료를 보장하는 구조는 아니다.

`parametrize`는 같은 검증 로직에 입력을 바꿔 독립 테스트 항목을 만든다.
marker는 smoke/regression/security/minio 등의 분류다. 실제 실행 차단은 별도의 collection/configuration hook이 담당한다.
`case_id` marker는 요구사항 ID를 JUnit property로 연결한다. 오류 code/HTTP와 데이터 bytes의 판정은 테스트 본문에 남긴다.

## 3. 구현 방법과 코드

| 파일 | 역할 |
|---|---|
| `tests/conftest.py` | CLI 옵션, 경로/marker별 실행 제한, fixture, 자원 보고서 |
| `tests/lab_support.py` | 생성 성공한 bucket과 등록 key 추적, 충돌/불확실성/정리 오류 처리 |
| `tests/common/test_bucket.py` | TC-001/002/006 |
| `tests/common/test_object.py` | TC-003/005/007 |
| `tests/common/test_integrity.py` | TC-004 크기 5종과 SHA-256 |
| `tests/minio/test_auth.py` | TC-008 잘못된 access key / secret key |
| `tests/unit/test_lab_support.py` | 대상 제한, 이름 충돌, 생성 불확실성, 정리 실패 등 네트워크 없는 검증 |
| `scripts/check_fixture_cleanup.py` | 별도 임시 테스트를 의도적으로 실패시켜 teardown 및 삭제 후 404 확인 |

예를 들어 실제 무결성 테스트는 다음 입력을 독립적으로 실행한다.

```python
import hashlib
import pytest

@pytest.mark.parametrize("size", [0, 1, 1024, 1024**2, 10 * 1024**2])
def test_size_and_sha256(s3_client, bucket, object_key, size):
    payload = bytes(range(256)) * (size // 256) + bytes(range(size % 256))
    s3_client.put_object(bucket, object_key, payload)
    actual = s3_client.get_bytes(bucket, object_key)
    assert s3_client.head_object(bucket, object_key)["ContentLength"] == size
    assert len(actual) == size
    assert hashlib.sha256(actual).digest() == hashlib.sha256(payload).digest()
```

전체 실행 가능한 코드는 `tests/common/test_integrity.py`를 참고한다.
세션의 인증 정보는 client 설정 안에 두며 repr에서 키를 가린다. body나 환경변수를 로그에 출력하지 않는다.
HTML 환경 표의 key/secret/password/token 항목은 가림 규칙을 둔다. 이는 임의의 debug 로그까지 정화하는 장치는 아니므로 `--showlocals`나 SDK debug 로그를 켜지 않는다.

### 격리와 cleanup

기본 bucket은 UUID를 포함한다. 길이 3/4 경계값은 소문자 난수 이름으로 기존 bucket을 먼저 head 조회하고 충돌 시 재시도한다.
짧은 이름 검증은 전용 로컬 서버에서 순차 실행하는 범위다. 다른 실행자와의 원자적 이름 예약이나 xdist 병렬 실행을 보장하지 않는다.
생성 거부나 기존 이름 충돌은 소유 자원으로 등록하지 않는다. 생성 응답이 불명확하면 UNKNOWN을 기록하며 임의로 삭제하지 않는다.

등록한 key는 쓰기 전에 추적한다. cleanup은 생성한 bucket의 등록 key만 지우며, 남은 미등록 데이터나 버전을 일괄 조회·삭제하지 않는다.
다른 object 때문에 bucket 삭제가 실패하면 자원 보고서에 FAIL을 남기고 teardown 오류로 처리한다.
한 bucket의 정리 실패가 다른 소유 bucket 정리를 중단시키지 않게 한다.

## 4. 터미널 실행 명령어

프로젝트 루트와 기존 Python 가상환경에서 실행한다. 새 의존성이나 이미지 재빌드는 필요하지 않다.

```bash
source .venv/bin/activate
# 기본 실행은 unit만 실행, 서비스 테스트는 명시적으로 skip
python -m pytest -q

# 로컬 서비스 검증
python scripts/init_lab_env.py
docker compose up -d --no-build minio
python scripts/volume_probe.py wait
python -m pytest tests/common tests/minio --target local -q \
  --junitxml reports/phase04-junit.xml \
  --html reports/phase04.html --self-contained-html \
  --lab-report reports/phase04-resources.json

# marker로 핵심 기능만 선택
python -m pytest tests/common tests/minio --target local -m smoke -q \
  --lab-report reports/phase04-smoke-resources.json

# 의도적 실패를 이용한 fixture 정리 검증 (정상 회귀 결과와 별도)
python -m scripts.check_fixture_cleanup

docker compose down
```

보조 스크립트의 내부 Pytest는 예상대로 `1 failed`, 종료 코드 1을 낸다.
그 뒤 cleanup PASS와 독립적인 head 404까지 확인해야 보조 스크립트 자체가 종료 코드 0으로 끝난다.
새로운 고유 JSON 경로를 사용하므로 이전 결과를 현재 성공으로 재사용하지 않는다.

## 5. 기대 결과와 검증 방법

이번 실제 실행은 [Phase 4 결과](phase-04-results.md)에 별도 기록했다.

- 기본 실행: unit 19개 PASS, 서비스 18개 SKIP. SKIP은 기능 성공으로 세지 않는다.
- 명시한 로컬 서비스 실행: 18개 PASS, 생성 bucket 16개 cleanup PASS. 이름 길이 2/64는 생성 거부이므로 소유 bucket이 없다.
- smoke 선택: 2개 PASS, 16개 deselected.
- 잘못된 access key는 InvalidAccessKeyId/403, 잘못된 secret은 SignatureDoesNotMatch/403을 확인한다.
- 이름 길이 거부가 SDK와 서버 중 어디에서 발생했는지 JUnit property에 남긴다. 이번 2/64 거부는 서버의 InvalidBucketName/400이었다.
- HTML은 사람이 읽는 요약, JUnit은 기계가 읽는 항목별 결과, JSON은 소유 자원과 정리 결과다. 이 세 결과를 서로 대신하지 않는다.
- 자원을 생성한 실행만 자원 JSON을 갱신한다. unit만 실행한 뒤 남아 있는 이전 JSON을 현재 실행 결과로 해석하지 않는다.

### 실행 정책

| 요청 | 동작 |
|---|---|
| target 생략 | 제공된 서비스 경로/marker는 skip, unit은 실행 |
| `--target local` | 공통 API와 MinIO 테스트 실행 |
| `--target ec2` 또는 `aws` | 설정 단계 UsageError, 종료 코드 4 |
| AWS 전용 marker | 현재 단계에서는 실행하지 않음 |
| destructive marker, 별도 옵션 없음 | skip |
| 파괴 옵션은 있으나 endpoint 미지정/불일치 | UsageError, 종료 코드 4 |
| local + 파괴 옵션 + 정확한 폐기 endpoint | destructive marker 실행을 허용하는 정책만 준비 |

파괴 실행 옵션은 `--run-destructive --disposable-endpoint <설정된 local endpoint>`다.
현재 저장소에는 컨테이너 재시작 등의 실제 destructive 테스트가 없다. 옵션 검증을 실제 장애 주입 통과로 표시하지 않는다.
이 정책은 제공하는 Pytest hook/fixture의 오실행 방지이며 임의 Python 코드나 외부 서버에 대한 보안 경계가 아니다.

## 6. 트러블슈팅

| 증상 | 확인과 조치 |
|---|---|
| 전부 service skip | target 생략 여부 확인. unit PASS만으로 기능 검증 성공을 주장하지 않음 |
| fixture setup 연결 실패 | Docker/ready/endpoint를 확인. 서버 미준비를 skip으로 바꾸지 않음 |
| 짧은 bucket 이름 충돌 | 전용 서버·순차 실행 확인. 충돌한 기존 bucket은 삭제하지 않음 |
| 잘못된 key 테스트에서 다른 오류 | 연결 장애/서명/권한 설정을 구분하고 기대 code와 HTTP를 함께 확인 |
| teardown ERROR | 자원 JSON의 FAIL/UNKNOWN과 bucket 확인. 다른 데이터나 버전을 재귀 삭제하지 않음 |
| 잘못된 `--lab-report` | 프로젝트 reports/ 아래 .json 경로만 허용 |
| intentional failure 출력 | 보조 스크립트에서만 예상되는 실패. 마지막 독립 삭제 확인 PASS까지 확인 |
| HTML에 민감정보가 들어갈 우려 | 기본 가림 규칙 확인, 환경/SDK debug/locals 출력 금지, 공개 전 원본 점검 |

구버전 Docker의 localhost 게시 포트 제약은 Phase 2의 제한을 그대로 따른다.
검증 종료 후 서버는 중지했고 named volume은 보존했다. AWS/IAM, 반복 안정성·성능·실제 장애 주입은 이번 결과 밖이다.

## 7. 예상 질문

1. **fixture scope를 다르게 둔 이유는?** 연결 client는 재사용하고 데이터는 테스트별로 분리해 격리와 실행 비용의 균형을 맞췄다.
2. **yield 이전에 setup이 실패하면 정리는 어떻게 되는가?** 그 fixture의 yield 이후 코드는 실행되지 않을 수 있다. 그래서 factory teardown을 자식의 자원 생성보다 먼저 등록하고 즉시 소유권을 기록했다.
3. **parameterize와 반복문은 어떻게 다른가?** 입력별 독립 node ID와 결과가 생겨 실패 조합을 직접 재실행할 수 있다.
4. **marker만으로 파괴 테스트를 막을 수 있는가?** 분류만으로는 부족하다. 실행 옵션과 대상 확인을 hook에서 검사하고 기본값은 실행하지 않게 했다.
5. **실패 시 cleanup이 되는지 어떻게 확인했는가?** 업로드 뒤 assertion을 의도적으로 실패시키고 teardown 결과와 별도 head 404를 확인했다.
6. **UNKNOWN을 왜 구분하는가?** 생성 응답 timeout은 서버 처리 여부를 단정할 수 없다. 근거 없이 소유권을 판단하거나 삭제하지 않기 위해서다.
7. **이번 결과가 flaky하지 않음을 입증하는가?** 아니다. 정상 회귀 1회, smoke 선택, 의도적 실패 정리만 확인했으며 반복·병렬 안정성은 별도 검증이다.

## 8. Git 커밋 메시지

권장 메시지: `feat: add isolated pytest API suite and execution guards`

```bash
git status --short
git diff --check
git diff
# 코드와 공개 가능한 요약 문서만 stage; .env/reports/phase-01-evidence.md 제외
git diff --cached
git commit -m "feat: add isolated pytest API suite and execution guards"
```

현재 요청에서는 자동 커밋·원격 push를 하지 않는다.

## 공식 문서

- [Pytest fixture와 teardown](https://docs.pytest.org/en/stable/how-to/fixtures.html)
- [Pytest parameterize](https://docs.pytest.org/en/stable/how-to/parametrize.html)
- [Pytest marker와 선택](https://docs.pytest.org/en/stable/example/markers.html)
- [S3 bucket 이름 규칙](https://docs.aws.amazon.com/AmazonS3/latest/userguide/bucketnamingrules.html)
