# Phase 3 — Boto3 CRUD와 공통 S3 client

## 1. 실습 목적

S3 요청·응답·오류를 이해하고 연결 설정과 검증 로직을 분리한다.
공통 client로 로컬 MinIO CRUD를 실행하고, 요구사항 → 케이스 → 코드 → 실제 결과의 연결을 만든다.
공통 Pytest fixture와 서비스 테스트 묶음은 Phase 4, AWS 실서비스 검증은 Phase 8의 범위다.

## 2. 기술 개념과 동작 원리

```mermaid
flowchart LR
    Scenario["CRUD 실습 / 향후 Pytest"] --> Adapter["S3Client · 공통 API"]
    Settings["S3Settings · 대상별 설정"] --> Adapter
    Adapter --> SDK["Boto3 · 요청 서명 / HTTP"]
    SDK --> Local["현재: loopback MinIO"]
    SDK -.-> Cloud["향후: EC2 MinIO / AWS S3"]
    Scenario --> Result["판정과 cleanup 결과 · 비밀값 없는 JSON"]
```

bucket은 object를 담는 저장 공간이며, key는 object를 식별하는 이름이다. 같은 key에 새 데이터를 올리는 것이 이번 실습의 Update다.
S3는 이 key를 일반 파일시스템 경로처럼 해석하지 않는다. 디렉터리처럼 보이는 구분자도 key 이름의 일부다.

Boto3는 AWS SDK다. 설정·인증·서명과 API 요청을 담당하고, assertion은 실습 또는 테스트 코드가 담당한다.
이 프로젝트의 adapter는 API를 단순화하되 오류를 일반적인 성공/실패 bool로 숨기지 않는다.
`create/head/put/delete`는 SDK 응답을 반환하고, `get_bytes`는 body를 읽고 닫은 bytes를 반환한다.
`list_keys`는 paginator로 여러 페이지를 읽는다. 이 편의 메서드는 소규모 실습용이며 전체 데이터/목록을 메모리에 담는다.

| 대상 | endpoint / 주소 방식 | 인증 / bucket 생성 |
|---|---|---|
| local | S3_ENDPOINT_URL, loopback만 허용, path-style | MinIO 전용 키. AWS 키로 fallback하지 않음 |
| ec2 | EC2_S3_ENDPOINT_URL, SSM 터널의 loopback, path-style | EC2_MINIO_ACCESS_KEY/SECRET_KEY 필수. 로컬 계정으로 대체하지 않음 |
| aws | SDK 기본 endpoint, auto | SDK session 기본 인증 체인. us-east-1 이외는 LocationConstraint 지정 |

AWS 분기는 `.env`를 읽거나 명시적 키를 전달하지 않는다. 자격증명 환경변수, 프로파일, 역할 등의 SDK 인증 체인을 따른다.
의도하지 않은 SDK endpoint 환경설정이 대상을 바꾸지 않도록 configured endpoint URL override는 사용하지 않는다.
이 adapter는 권한/비용 승인 장치가 아니며, AWS 객체 생성/삭제는 승인된 후속 단계에서만 수행한다.

## 3. 구현 방법과 코드

- `clients/s3_client.py`: 대상별 설정, 기본 연결 제한, CRUD, pagination, 다운로드 stream 종료.
- `scripts/crud_demo.py`: local 전용 실행, 고유 bucket, 크기/해시 비교와 대표 오류 판정, finally cleanup.
- `tests/unit/`: 네트워크 없이 요청 인자·설정 경계·cleanup 실패를 검증. Dummy 키와 Stubber/Mock만 사용.
- `docs/requirements.md`, `test-plan.md`, `test-cases.md`, `defect-report.md`: 검증 설계와 추적성.

실제 adapter의 리전 분기 핵심 코드는 아래와 같다. 전체 생성·삭제와 예외 처리를 포함한 실행 코드는 demo를 사용한다.

```python
def create_bucket(self, bucket):
    params = {"Bucket": bucket}
    if self.settings.target == "aws" and self.settings.region != "us-east-1":
        params["CreateBucketConfiguration"] = {"LocationConstraint": self.settings.region}
    return self.sdk.create_bucket(**params)
```

다운로드 후에는 응답 body를 닫는다. SDK 오류는 code/status로 판정하고 예외 본문 전체를 출력하지 않는다.

```python
def get_bytes(self, bucket, key):
    response = self.sdk.get_object(Bucket=bucket, Key=key)
    with response["Body"] as body:
        return body.read()
```

데이터는 다운로드한 bytes의 크기·SHA-256으로 비교한다. ETag는 multipart/암호화 조건에 따라 파일 전체 MD5가 아닐 수 있다.
자동 재시도는 최초 요청 한 번으로 제한해 첫 오류를 관찰한다. 재시도 정책 검증은 별도 실험으로 설계한다.

## 4. 터미널 실행 명령어

프로젝트 루트에서 실행한다. 의존성 추가나 이미지 재빌드는 필요하지 않다.

```bash
source .venv/bin/activate
python scripts/check_environment.py
# 서버 없이 adapter 자체를 검증한다.
python -m pytest tests/unit -q

# 기존 로컬 실습 이미지를 재사용한다.
python scripts/init_lab_env.py
docker compose up -d --no-build minio
python scripts/volume_probe.py wait
python -m scripts.crud_demo
# 종료 후 named volume은 유지한다.
docker compose down
```

`python -m scripts.crud_demo`는 local 전용이며 AWS 대상 선택 인자가 없다.
모듈 실행은 프로젝트 루트를 Python import 경로에 포함하므로 `python scripts/crud_demo.py` 대신 위 명령을 사용한다.
결과 JSON은 Git에서 제외한 `reports/phase03-crud.json`에 기록된다. 반복 실행 시 최신 결과로 교체된다.
비밀값을 읽는 `.env`는 기존 생성 도구의 단순 KEY=value 형식을 사용하고 shell 환경변수가 우선한다.

## 5. 기대 결과 및 검증 방법

실습 순서:

1. 실행 전용 UUID bucket 생성, head 조회.
2. 1216B 파일 업로드, 목록과 metadata/다운로드 크기·SHA-256 비교.
3. object가 남은 bucket 삭제 요청이 BucketNotEmpty인지 확인.
4. 같은 key에 24B 데이터로 덮어쓰기 후 최신 bytes 확인.
5. object 삭제 후 NoSuchKey/404와 비어 있는 목록 확인.
6. 빈 bucket 삭제 후 head의 404 확인.
7. 예외가 발생해도 생성에 성공한 이번 자원의 정리를 시도하고 결과를 따로 기록.

정상 종료 출력은 `RESULT: PASS / cleanup=PASS`다. 지정된 전체 파일 크기 경계값을 검증한 결과는 아니다.
단위 검증에서 사용하는 Stubber는 HTTP 요청 없이 호출 인자와 미리 지정한 응답을 검증한다.
AWS 리전별 단위 검증 통과를 AWS 실제 bucket 생성 성공으로 해석하지 않는다.
실제 결과와 명령은 [Phase 3 실행 결과](phase-03-results.md)를 참고한다.

## 6. 트러블슈팅

| 증상 | 확인 / 대응 |
|---|---|
| No module named clients | 프로젝트 루트에서 `python -m scripts.crud_demo` 실행 |
| loopback endpoint 오류 | local 설정은 localhost/127.0.0.1/::1만 허용. EC2는 SSM 터널 사용 |
| MinIO 키 없음 | init_lab_env 실행 및 환경변수 확인. AWS 키로 대체하지 않음 |
| EndpointConnectionError | Docker 서버, Compose 상태, ready 확인. 연결 문제를 제품 결함으로 바로 분류하지 않음 |
| SignatureDoesNotMatch / InvalidAccessKeyId | 컨테이너와 실행 프로세스의 MinIO 계정이 일치하는지 확인. 값은 로그에 출력하지 않음 |
| IllegalLocationConstraintException | AWS 리전과 bucket 생성 인자 확인. us-east-1과 나머지 리전의 규칙 구분 |
| 없는 key에서 403 | GetObject/ListBucket 권한 확인. AWS에서는 ListBucket 권한에 따라 404 대신 403일 수 있음 |
| BucketNotEmpty | 이번 실행의 알려진 key만 정리. 버전·다른 object를 임의로 재귀 삭제하지 않음 |
| cleanup=UNKNOWN | bucket 생성 응답 timeout 등의 불확실성. 보고서의 후보 bucket을 지정 대상에서 확인한 뒤 소유권·정리 여부 판단 |
| cleanup=FAIL | 원래 실패와 별도 조사. 성공률에서 누락하거나 모든 bucket을 일괄 삭제하지 않음 |

현재 demo는 신규/버저닝 미활성 bucket만 대상으로 한다. 잘못된 키·제한 IAM 정책·버저닝·Object Lock·multipart 정리는 아직 검증하지 않았다.
SDK 상세 debug 로깅은 자격증명/서명 노출 가능성이 있어 기본 실습에서는 켜지 않는다.

## 7. 예상 질문

1. **왜 adapter를 두는가?** endpoint·인증·리전 규칙을 한 곳에서 관리하고 테스트에는 검증 의도를 남기기 위해서다. provider 차이는 감추지 않는다.
2. **SDK 예외와 서버 오류는 어떻게 구분하는가?** ParamValidationError는 서버 요청 전 검증일 수 있고, ClientError는 서버의 code/status를 확인한다. 연결 실패는 환경 상태와 함께 조사한다.
3. **없는 object는 언제나 404인가?** 아니다. AWS에서는 ListBucket 권한에 따라 403을 받을 수 있어 권한 전제를 함께 기록한다.
4. **ETag 대신 SHA-256을 계산한 이유는?** multipart·암호화 조건에 따라 ETag를 파일 전체 해시로 가정할 수 없어서 다운로드 bytes를 직접 비교했다.
5. **왜 list_objects_v2를 한 번만 호출하면 안 되는가?** 응답이 여러 페이지일 수 있으므로 continuation token을 처리해야 한다.
6. **왜 다운로드 body를 닫는가?** 응답 stream과 연결 자원을 정리해 반복 실행에서 자원 누적을 줄이기 위해서다.
7. **테스트 실패 뒤 cleanup이 성공하면 PASS인가?** 아니다. 원래 검증은 FAIL이며 cleanup은 별도 PASS다. cleanup도 실패하면 잔존 자원 정보를 남긴다.
8. **단위 검증만으로 AWS 호환성을 주장할 수 있는가?** 아니다. 인자 구성 검증과 실제 정책·네트워크·서비스 동작 검증은 다르다.

## 8. Git 커밋 메시지

권장 메시지: `feat: add shared S3 client and local CRUD learning workflow`

```bash
git status --short
git diff --check
git diff
# 검토한 코드와 문서만 stage; .env/reports는 제외
# git add clients scripts/crud_demo.py scripts/__init__.py tests/unit docs README.md .env.example
git diff --cached
git commit -m "feat: add shared S3 client and local CRUD learning workflow"
```

docs 전체를 stage할 때 로컬 전용 phase-01-evidence.md의 ignore 규칙을 유지한다.
현재 단계에서는 자동 커밋과 원격 push를 하지 않는다.

## 공식 근거

- [Boto3 인증 체인](https://docs.aws.amazon.com/boto3/latest/guide/credentials.html)
- [bucket 생성과 리전](https://docs.aws.amazon.com/boto3/latest/reference/services/s3/client/create_bucket.html)
- [GetObject의 권한별 403/404](https://docs.aws.amazon.com/AmazonS3/latest/API/API_GetObject.html)
- [ETag와 데이터 무결성](https://docs.aws.amazon.com/AmazonS3/latest/userguide/checking-object-integrity-upload.html)
