# 테스트 케이스 설계

아래 ‘관측’은 실제 실행 범위이며 provider별/후속 단계 케이스까지 모두 검증했다는 의미는 아니다. Phase 4 로컬 suite는 총 18개다.
요구사항은 [요구사항 추적성](requirements.md), 실행 조건과 안전 기준은 [테스트 계획](test-plan.md)을 따른다.

| ID / 요구사항 | 대상 / 전제 | 절차 | 기대 결과 | 현재 관측 |
|---|---|---|---|---|
| TC-001 / RQ-S3-001 | 공통, 전용 고유 bucket | 생성 → head 조회 → 빈 상태 삭제 → head 조회 | 상태 전이 성공, 충분한 조회 권한에서 삭제 후 404 | Phase 4 local 자동화 PASS |
| TC-002 / RQ-S3-002 | 공통, 이름 길이 외 조건은 유효 | 2/3/4/62/63/64 길이로 생성, 성공한 자원 정리 | 3~63 길이 허용; 거부가 SDK/서버 어디서 발생했는지 기록 | Phase 4 길이 6종 local PASS |
| TC-003 / RQ-S3-003 | 공통, 생성한 bucket만 사용 | 업로드 → list/head/get → 삭제 → list | key 조회, 내용/크기 일치, 삭제 후 목록에서 제외 | Phase 4 local 자동화 PASS |
| TC-004 / RQ-DATA-001 | 공통, 새 key와 생성 데이터 | 0B/1B/1KiB/1MiB/10MiB 업로드/다운로드 | 각 크기와 SHA-256 일치 | Phase 4 크기 5종 local PASS |
| TC-005 / RQ-ERR-001 | 공통, GetObject/ListBucket 허용, 없는 key | get_object 호출 | NoSuchKey/404; 정책 때문에 403이면 이 케이스의 전제부터 점검 | Phase 4 local root 조건 PASS |
| TC-006 / RQ-ERR-002 | 공통, object가 남은 bucket | delete_bucket 호출 | BucketNotEmpty; 이후 자신의 object만 정리 | Phase 4 local 자동화 PASS |
| TC-007 / RQ-S3-003 | 공통, 버저닝 미활성 | 같은 key에 A → B 업로드 → get | B의 bytes 반환 | Phase 4 local 자동화 PASS |
| TC-008 / RQ-AUTH-001 | MinIO/AWS 별도, 전용 음성 인증 설정 | 잘못된 access key와 secret 각각 요청 | 인증 거부. 환경별 코드/HTTP 기록, 민감값 미기록 | Phase 4 MinIO 2종 PASS, AWS 미검증 |
| TC-009 / RQ-AUTH-002 | AWS/MinIO 정책 별도, 허용·거부 역할 준비 | 동일 API를 권한별 호출 | 정책표와 실제 허용/거부가 일치 | 미실행 |
| TC-010 / RQ-REC-001 | MinIO, 전용 컨테이너와 volume | 업로드 → 재시작/재생성 → ready/get | 데이터 유지, 복구 관측 조건/시간 기록 | Phase 2 수동 성공; 자동화 예정 |
| TC-011 / RQ-REC-002 | Kind, 전용 Pod/PVC | 업로드 → Pod 삭제/재생성 → get | PVC 데이터 유지, readiness 회복 | 미실행 |
| TC-012 / RQ-CI-001 | 테스트 저장소 CI 규칙과 배포 승인 경로 | 의도적 실패 주입, merge/deploy 시도 | 차단 및 실패 artifacts 보존, 종료 cleanup | 미실행 |
| TC-013 / RQ-RES-001 | 별도 폐기 대상, 부하/중단 조건 사전 정의 | 동시 요청 중 지정 장애, 재개 후 조회 | 정의한 성공·실패·재시도·무결성 기준에 부합 | 미실행, 선택 확장 |

## 현재 코드와 증거 연결

- `clients/s3_client.py`: 공통 API adapter. 이 파일 자체를 테스트 케이스 통과 증거로 보지 않는다.
- `scripts/crud_demo.py`: TC-001/003/005/006/007의 로컬 대표 경로 및 TC-004의 임의 크기 샘플 실습.
- `tests/unit/test_s3_client.py`: 리전별 요청 인자, pagination, stream 종료, 설정 경계와 오류 전달 검증.
- `tests/unit/test_crud_cleanup.py`: 실패 시 자신의 자원만 정리하고, cleanup 실패와 원본 오류를 분리하며 민감 본문을 제외하는지 검증.
- Phase 4: `tests/common/test_bucket.py`는 TC-001/002/006, `test_object.py`는 TC-003/005/007, `test_integrity.py`는 TC-004를 로컬에서 검증했다.
- `tests/minio/test_auth.py`는 TC-008의 잘못된 access/secret을 각각 검증했다. AWS 인증/권한 검증은 아직 하지 않았다.
- `tests/conftest.py`와 `tests/lab_support.py`는 격리·cleanup·실행 제한, `tests/unit/test_lab_support.py`와 실패 probe는 해당 경계의 근거다.
