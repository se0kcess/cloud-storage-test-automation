# 검증 요구사항과 추적성

범위: S3 general purpose bucket 기반 공통 API와 대상별 인증·복구 검증.
현재 실서비스 검증 대상은 로컬 MinIO뿐이다. EC2/AWS는 후속 단계에서 별도 승인·권한·비용 확인 후 실행한다.
요구사항 ID는 원본 명세의 TC-001~013과 연결하고, 실제 실습 결과와 향후 자동화를 구분한다.

| 요구사항 ID | 요구사항 / 판정 기준 | 케이스 | 우선순위 | 현재 근거 |
|---|---|---|---|---|
| RQ-S3-001 | bucket 생성·조회·비어 있을 때 삭제 가능 | TC-001 | P0 | Phase 4 로컬 자동화 PASS |
| RQ-S3-002 | bucket 이름 길이 3~63 경계 준수; SDK/서버 거부 구분 | TC-002 | P1 | Phase 4 길이 6종 PASS, 무효 길이는 서버 거부 |
| RQ-S3-003 | object CRUD와 버저닝 미활성 조건의 동일 key 최신값 조회 | TC-003, TC-007 | P0 | Phase 4 로컬 자동화 PASS |
| RQ-DATA-001 | 0B/1B/1KiB/1MiB/10MiB의 크기·SHA-256 일치 | TC-004 | P0 | Phase 4 크기 5종 PASS |
| RQ-ERR-001 | 조회 권한과 목록 권한 조건을 갖춘 없는 key 요청이 NoSuchKey/404 | TC-005 | P1 | Phase 4 로컬 root 조건 PASS |
| RQ-ERR-002 | object가 남은 bucket 삭제를 BucketNotEmpty로 거부 | TC-006 | P1 | Phase 4 로컬 자동화 PASS |
| RQ-AUTH-001 | 잘못된 자격증명으로 데이터 접근 불가 | TC-008 | P0 | Phase 4 MinIO access/secret 음성 2종 PASS; AWS 미검증 |
| RQ-AUTH-002 | 최소 권한 정책의 허용·거부가 실제 요청과 일치 | TC-009 | P0 | 설계 완료, 실행 예정 |
| RQ-REC-001 | 컨테이너 재시작·재생성 후 데이터 유지와 복구 시간 관측 | TC-010 | P1 | Phase 2 수동 실습, 자동화 예정 |
| RQ-REC-002 | Pod 재생성 후 PVC 데이터와 readiness 회복 | TC-011 | P1 | Kubernetes 단계 예정 |
| RQ-CI-001 | 필수 CI 실패 시 merge/deploy 차단과 증거 보존 | TC-012 | P0 | CI 단계 예정 |
| RQ-RES-001 | 정의한 동시 요청·중단 조건에서 응답/재시도/무결성 판정 | TC-013 | P2 | 별도 조건 정의 후 선택 실행 |
| RQ-SAFE-001 | 실행별 bucket 격리, 생성 자원만 정리, 실패와 cleanup 결과 구분 | 공통 실행 조건 | P0 | Phase 4 fixture·정상 정리·의도적 실패 후 404 확인; 단위 검증 병행 |
| RQ-EVID-001 | 비밀값 없는 실제 결과·결함·제한 기록 | 모든 케이스 | P0 | 로컬 JSON 및 단계별 요약, CI artifacts는 예정 |

P0는 우선 구현할 핵심 조건, P1은 회귀 범위 확장, P2는 별도 실험 범위다. P2가 자동으로 필수 품질 게이트에 포함되는 것은 아니다.

## 범위와 전제

- root 계정으로 CRUD가 성공한 사실은 제한 권한 정책 검증이 아니다.
- MinIO의 HTTP endpoint/path-style과 AWS의 endpoint·인증 체인·리전 규칙을 분리한다.
- AWS S3 Express directory bucket, versioning/Object Lock, multipart upload 정리, HA는 현재 공통 client 실습 범위 밖이다.
- 기본 재시도는 최초 요청 한 번으로 제한한다. 오류 관측과 재시도 실험의 결과가 섞이지 않도록 한다. 병렬/반복 안정성은 아직 검증하지 않았다.
- 복구 60초는 명세의 초기 가설이며, 성능 목표와 함께 측정 후 확정한다.
- 공통 client의 삭제 메서드는 빈 bucket만 삭제한다. 버전·delete marker·알 수 없는 object를 재귀 삭제하지 않는다.
