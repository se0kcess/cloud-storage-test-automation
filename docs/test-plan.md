# 테스트 계획 — Phase 4 실행 기준

## 목표와 실행 계층

1. **네트워크 없는 단위 검증:** 설정 경계, AWS/MinIO 요청 분기, pagination, 응답 stream 종료, 오류 보존, 실패 시 cleanup을 검증한다. Stubber/Mock의 성공을 AWS 기능 통과로 계산하지 않는다.
2. **로컬 CRUD 실습:** `python -m scripts.crud_demo`로 실제 MinIO의 API와 대표 오류를 관찰한다. 전용 고유 bucket만 생성하고 finally에서 자신의 object/bucket을 정리한다.
3. **공통 API 회귀 자동화:** fixture·parameterize·marker와 `pytest --target local`로 테스트별 준비/판정/cleanup을 분리했다. 정상 로컬 suite 18개와 실패 후 정리를 확인했다.
4. **대상별 검증 — 후속 예정:** MinIO 복구, AWS IAM/정책, Kubernetes PVC/probe를 공통 기능과 별도 실행한다.

## 대상과 자격증명

| 대상 | 접속 / 자격증명 | 현재 상태 |
|---|---|---|
| local | loopback MinIO, MINIO_ROOT_USER/PASSWORD | Phase 4 로컬 서비스 18개 통과 |
| ec2 | SSM 포트 전달의 loopback MinIO, 별도 MinIO 계정 | client 설정 경로만 준비, 실환경 미검증 |
| aws | SDK 기본 endpoint/인증 체인, 명시적 리전 | 요청 형식 단위 검증만 완료 |

CRUD demo는 local만 실행한다. 공통 library는 AWS API 호출을 기술적으로 지원하지만 비용·삭제 승인 장치가 아니므로 승인 없이 AWS mutation에 사용하지 않는다.
Pytest는 target 미지정 시 서비스 skip, local 명시 시 서비스 실행, ec2/aws 지정은 설정 단계 거부다. destructive marker는 기본 skip이고 별도 옵션과 정확한 폐기 endpoint 확인이 필요하다. 현재 실제 파괴 테스트 본문은 없다.
단위 검증은 가짜 키가 설정된 SDK session 또는 Mock을 사용하며 실제 네트워크를 호출하지 않는다.

## 진입 조건

- Python 3.12와 고정 의존성 점검 통과.
- Docker 이미지가 Phase 2에서 검증한 image ID와 일치하고 loopback 경로에서 ready 응답 확인.
- 전용 실습 환경이며 운영/공유 bucket을 사용하지 않음.
- 실제 클라우드 실행은 비용·계정·리전·권한·폐기 가능한 자원 범위를 별도 확인 및 승인.
- 구버전 Docker의 포트 게시 제약은 Phase 2 문서의 제한을 따른다. 외부 네트워크 격리까지 검증했다고 주장하지 않는다.

## 테스트 데이터와 격리

UUID 기반 `phase03-...` bucket으로 충돌 가능성을 낮추고 다른 실행의 bucket을 재사용하지 않는다.
Phase 3 demo는 1216B 샘플과 24B 덮어쓰기 데이터를 사용했다. Phase 4는 지정 크기 5종을 parameterize해 실제 로컬 서버에서 검증했다.
짧은 이름은 소문자 난수, 생성 전 head 확인과 충돌 오류 재시도를 사용한다. 전용 로컬 대상의 순차 실행만 검증했으며 다중 실행자의 원자적 예약과 병렬 안전은 보장하지 않는다.
이름 충돌 시 기존 bucket을 자신의 자원으로 취급하거나 삭제하지 않는다.

## 판정 및 실패 분류

- 입력/SDK 검증 실패: ParamValidationError 등. 서버가 요청을 처리했다고 기록하지 않는다.
- 서버 거부: ClientError의 오류 코드와 HTTP 상태로 기대 조건을 확인한다. 모든 4xx를 동일한 성공으로 처리하지 않는다.
- 환경 실패: EndpointConnectionError, timeout, 인증 설정 누락 등. 제품 결함으로 즉시 판정하지 않고 ready·대상·정책과 함께 조사한다.
- 데이터 실패: 크기 또는 SHA-256 불일치. ETag를 일반적인 파일 해시로 가정하지 않는다.
- cleanup 실패: 원래 테스트 실패와 별도 기록하고 실행 성공으로 처리하지 않는다.
- bucket 생성 응답이 timeout인 경우 서버 처리 여부가 불확실하다. demo는 cleanup UNKNOWN과 후보 이름을 남기며 임의 소유권 판단/재귀 삭제를 하지 않는다.

## 종료 조건과 품질 게이트

Phase 3 완료 조건은 client 단위 검증, 로컬 CRUD, 비밀값 없는 결과 및 추적성 문서다.
전체 서비스 테스트 통과율이나 CI 게이트 검증 완료를 의미하지 않는다.
Phase 4에서는 로컬 suite 18개를 통과했으며 실제 범위와 한계는 별도 결과 문서에 기록했다. 제한 IAM 정책·복구 자동화·CI gate는 이 결과에 포함하지 않는다.
지정한 필수 실행 범위는 모두 통과하고, 데이터 불일치/비인가 성공은 0건이어야 한다.
cleanup 실패나 필수 테스트 누락을 성공률 계산에서 숨기지 않는다.

## 증거와 결함 기록

- 원본: Git에서 제외한 `reports/phase03-crud.json`.
- 요약: `docs/phase-03-results.md`에 환경·실행 명령·관측 결과·한계 기록.
- Phase 4 원본: reports/의 HTML/JUnit/자원 JSON. 정상 실행과 의도적 실패 probe 결과를 분리하며 요약은 `docs/phase-04-results.md`에 기록.
- 재현할 결함이 발견되면 `docs/defect-report.md`의 양식으로 기대/실제 결과, 재현 조건과 재검증을 연결.
- 전체 SDK 응답, 서명된 요청, 환경변수, 비밀값, 원본 예외 본문을 보고서에 넣지 않음.
- unit 실패와 실제 MinIO 실패, AWS 실환경 결과를 서로 다른 실행 범주로 유지.
