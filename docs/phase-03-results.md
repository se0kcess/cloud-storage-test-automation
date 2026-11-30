# Phase 3 — 실제 실행 결과

실행일: 2026-11-30 (Asia/Seoul). 로컬 실서버 실습과 네트워크 없는 단위 검증을 구분한다.

## 환경과 실행 명령

- Python 3.12.1, Boto3/Botocore 1.44.12, Pytest 9.2.0. 의존성 변경 없음.
- Docker Engine 20.10.21 / Compose v2.12.2 / linux/arm64 MinIO.
- 기존 이미지 `sha256:2e7a15b19174e97b7af700b5addc1d793b40dbe493b8fd94f22d5490177da584` 재사용. 이미지 재빌드/다운로드 없음.
- Phase 1 환경 점검 통과. 이번 시작 시 디스크 여유 약 3.3GiB.

```bash
.venv/bin/python -m pytest tests/unit -q
docker compose up -d --no-build minio
.venv/bin/python scripts/volume_probe.py wait
.venv/bin/python -m scripts.crud_demo
docker compose down
```

## 로컬 MinIO 실습 결과

실제 로컬 CRUD를 고유 bucket으로 두 번 실행했고 두 실행 모두 `PASS / cleanup=PASS`로 종료했다.
두 번째 실행은 payload 크기/해시 보고 항목을 추가한 코드로 실행했다.
원본 JSON은 최신 실행 한 건을 `reports/phase03-crud.json`에 보존하며 Git에서는 제외한다.

| 판정 단계 | 실제 관측 |
|---|---|
| TC-001 생성/조회 | 고유 bucket 생성과 head 성공 |
| TC-003 업로드/목록 | key가 목록에 존재 |
| TC-004 일부 | 1216B 업로드/다운로드/metadata 크기 및 SHA-256 일치 |
| TC-006 | object가 남은 bucket 삭제가 BucketNotEmpty로 거부됨 |
| TC-007 | 같은 key를 24B 새 데이터로 덮어쓴 뒤 최신 bytes 반환 |
| TC-005 | object 삭제 후 NoSuchKey / HTTP 404 |
| TC-003 삭제 확인 | object 목록이 비어 있음 |
| TC-001 삭제 확인 | 빈 bucket 삭제 후 head가 HTTP 404 |
| 정리 | 이번 object/bucket 삭제 완료, cleanup PASS |

이 표의 8개 판정은 8개의 독립 Pytest 서비스 테스트가 아니다. 한 CRUD 시나리오 안에서 순서대로 관측한 결과다.
TC-004의 명세상 전체 파일 크기 조합은 아직 검증하지 않았다.

## 단위 검증 결과

최종 실행: `11 passed, 7 subtests passed in 0.50s`, 종료 코드 0.
11개 test method 안의 일부 입력 조합 7개가 subtest로도 집계됐다. 이를 18개의 독립 서비스 테스트로 세지 않는다.

- MinIO 외부 endpoint·URL 내 자격증명·잘못된 경로 거부.
- MinIO 키가 없을 때 AWS 키로 대체하지 않음.
- 설정 repr에서 MinIO 키 제외.
- EC2 지정 시 로컬 endpoint/계정 재사용 거부, 명시적 EC2 설정만 선택.
- AWS 설정은 로컬 .env 계정/endpoint를 사용하지 않으며 session에 명시적 키를 전달하지 않음.
- AWS 서울/us-east-1 및 로컬 bucket 생성 인자를 Stubber로 검증.
- 두 페이지 object 목록을 모두 읽음.
- 다운로드 response stream 종료.
- BucketNotEmpty 오류 보존.
- 업로드 실패 후에도 이번 object/bucket 정리 시도; 원본 오류 본문이 출력/JSON에 포함되지 않음.
- cleanup 실패가 원래 실패를 숨기지 않으며 outcome FAIL 유지.

Mock/Stubber에는 가짜 키와 지정한 응답만 사용했다. 실제 AWS 자격증명·STS·S3 네트워크 요청은 사용하지 않았다.

## 결과 범위와 남은 작업

- 실제 확인한 대상은 로컬 MinIO뿐이다. EC2와 AWS는 설정/요청 구성 수준만 준비했다.
- 신규/버저닝 미활성 bucket과 로컬 root 계정 조건이다. 제한 IAM 정책이나 잘못된 자격증명 테스트는 아니다.
- 단위 검증이 Linux CI, 서버의 pagination 실동작, 네트워크 장애, cleanup timeout까지 입증하지는 않는다.
- 생성 응답 timeout은 소유 자원 생성 여부가 불명확하므로 UNKNOWN으로 기록한다. 이 timeout 경로의 실서버 장애 주입은 미수행.
- `pytest --target`, 공통 서비스 fixture·parameterize·marker 실행 차단과 서비스 회귀 파일은 Phase 4에서 구현한다.
- 이번 구현 중 실제 새 제품 결함을 발견했다고 주장하지 않는다. 결함 문서는 향후 재현 기록 양식으로 추가했다.

## 종료 상태

이번 실행이 만든 두 개의 서로 다른 bucket은 각각 정상 경로에서 삭제 후 404로 확인했다.
시작 전 실습 서버는 중지 상태였으며 검증 후에도 `docker compose down`으로 중지했다.
named volume `cloud-storage-qa-lab_minio-data`는 보존했다. AWS 자원 생성/변경과 Git 커밋·push는 수행하지 않았다.
.env, 원본 reports, 로컬 전용 phase-01-evidence.md는 기존 제외 규칙을 유지한다.
