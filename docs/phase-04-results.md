# Phase 4 — 실제 실행 결과

실행일: 2026-12-01 (Asia/Seoul). 로컬 MinIO 통합 검증과 네트워크 없는 단위 검증을 구분한다.

## 환경

- Python 3.12.1 / Pytest 9.2.0 / Boto3·Botocore 1.44.12 / pytest-html 4.2.0.
- Docker Engine 20.10.21 / Compose v2.12.2 / macOS arm64.
- MinIO RELEASE.2025-10-15T17-29-55Z, 기존 image ID `sha256:2e7a15b19174e97b7af700b5addc1d793b40dbe493b8fd94f22d5490177da584` 재사용.
- 새 의존성/이미지 설치 없음. 시작 시 디스크 여유 약 2.5GiB.

## 실행별 관측

| 실행 | 실제 결과 | 의미 |
|---|---|---|
| `python -m pytest -q` | 19 passed, 18 skipped, 9 subtests passed / 0.54초 / exit 0 | 서버 중지 상태에서 unit 실행, 서비스는 target 미지정으로 skip |
| `pytest tests/common tests/minio --target local ...` | 18 passed / 0.83초 / exit 0 | 실제 로컬 서비스 검증 |
| 위 실행의 자원 JSON | 16개 CREATED, cleanup PASS 16개 | 길이 2/64 거부는 생성 자원에 포함하지 않음 |
| `--target local -m smoke` | 2 passed, 16 deselected / 0.17초 / exit 0 | marker 선택 확인 |
| 의도적 assertion 실패 probe | 내부 Pytest 1 failed / exit 1 | 정상 회귀와 분리한 음성 검증 |
| probe의 teardown·독립 조회 | cleanup PASS, head 404 / wrapper exit 0 | 테스트 본문 실패 후에도 생성 자원 정리 확인 |
| aws/ec2 수집 시도 | 각 exit 4 | AWS/EC2 실행 전에 거부 |
| endpoint 누락/불일치 파괴 옵션 | 각 exit 4 | 대상 확인 없는 파괴 실행 거부 |
| 임시 marker 정책 테스트, 기본 옵션 | destructive/AWS 합성 테스트 2개 skip | 실제 서버 호출 없음 |
| 같은 임시 테스트, 정확한 폐기 endpoint/옵션 | 합성 destructive 1 passed, AWS 1 skipped | assert True만 실행, 실제 파괴 작업 없음 |

의도적 실패 probe는 최초 실행 후 이전 보고서 재사용 방지를 위해 고유 JSON 경로로 수정했고 다시 검증했다.
고유 경로 최종 실행의 내부 Pytest는 1 failed / 0.36초였으며 wrapper가 cleanup과 head 404 확인 후 성공했다.
단위 subtest는 19개의 test method 안의 입력 조합이다. 별도 서비스 통과 수로 합산하지 않는다.
각 시간은 단일 실행 관측값이며 성능 baseline/P95 또는 반복 안정성 결과가 아니다.

## 기능·경계값·인증 연결

| 케이스 | 조합 수 | 실제 결과 |
|---|---|---|
| TC-001 bucket 생성/head/삭제 | 1 | PASS, 삭제 후 head 404 |
| TC-002 이름 길이 | 6 | 3/4/62/63 허용, 2/64 서버 InvalidBucketName/400 |
| TC-003 object CRUD | 1 | PASS |
| TC-004 크기와 SHA-256 | 5 | 0B/1B/1KiB/1MiB/10MiB 모두 일치 |
| TC-005 없는 key | 1 | NoSuchKey/404 |
| TC-006 비어 있지 않은 bucket | 1 | BucketNotEmpty/409 |
| TC-007 덮어쓰기 | 1 | 버저닝 미활성 확인 후 최신 bytes 반환 |
| TC-008 인증 음성 | 2 | InvalidAccessKeyId/403, SignatureDoesNotMatch/403 |

총 18개 로컬 테스트다. TC-009 제한 권한 정책, TC-010 복구 자동화, TC-011 Kubernetes,
TC-012 CI 품질 게이트, TC-013 부하/네트워크 중단은 이번 자동화 성공 수에 포함하지 않는다.
TC-010은 기존 Phase 2 수동 실습 기록과 구분한다.

## 자원 격리와 보고서 확인

- 기본 bucket은 UUID 이름, 길이 3/4는 기존 이름 head 확인과 충돌 오류 재시도 방식이다.
- 짧은 이름의 다중 실행자 예약/병렬 안전은 입증하지 않았다. 전용 로컬 대상에서 순차 실행했다.
- unit에서는 기존 bucket 충돌 시 소유하지 않음, 생성 응답 불명확 시 UNKNOWN, 미등록 key 미삭제, cleanup 오류에도 다른 bucket 정리 지속을 확인했다.
- 실제 실패 probe는 본문 assertion 실패 후 fixture cleanup과 삭제 후 404를 확인했다. cleanup 자체 실패의 실서버 장애 주입은 수행하지 않았다.
- JUnit testcase 18개를 파싱했고 `case_id`, 이름 길이 거부의 `validation_layer=server` property를 확인했다.
- 해당 시점 phase04 HTML/JUnit/JSON 7개 파일에 실제 MinIO 계정/비밀번호 문자열이 포함되지 않았음을 점검했다. 모든 종류의 민감정보에 대한 포괄적 보안 감사를 의미하지 않는다.

원본은 모두 Git 제외 reports/에 둔다.

- `phase04.html`: self-contained HTML 요약
- `phase04-junit.xml`: 정상 서비스 실행 18개 결과
- `phase04-resources.json`: 정상 서비스 자원 정리
- `phase04-smoke-resources.json`: smoke 실행 자원 정리
- `phase04-failure-<고유 ID>.json`, `phase04-failure-resources.json`: 의도적 실패 정리 검증
- `phase04-expected-failure.xml`: 의도한 assertion 실패의 별도 JUnit

## 한계와 종료 상태

local 전용 검증이며 AWS/EC2 실서비스 요청은 하지 않았다. 새 버전의 MinIO/Docker 지원 여부나 Linux CI 호환성을 확인한 결과가 아니다.
현재 destructive 테스트 본문은 없고 기본 skip/옵션/endpoint 확인 정책만 구현했다.
`--target`을 생략한 서비스 skip을 기능 통과로 계산하지 않는다. 이후 CI에서는 명시적 로컬 통합 검증 명령을 사용해야 한다.
프로세스 강제 종료, 호스트 장애, 버저닝/Object Lock/multipart 정리, 장기간 잔존 자원 점검은 범위 밖이다.

검증 후 서버/전용 네트워크는 `docker compose down`으로 종료했고 `cloud-storage-qa-lab_minio-data` volume은 보존했다.
실제 자격증명·원본 reports·phase-01-evidence.md 제외 규칙은 유지했다. 커밋·push와 AWS 자원 변경은 하지 않았다.
