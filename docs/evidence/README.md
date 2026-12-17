# 검증 증거 목록

2026-12-17에 수집한 실제 실행·시험 기록이다. [index.json](index.json)에 사례 ID·종류·결과·파일 SHA-256을 기록했다. JSON은 원본 검증 결과를 복사하되 개인 경로·내부 호스트 표기·비공개 캡처 경로를 제거했다. 터미널 전사 TXT는 사용자가 제공한 출력에서 프롬프트 줄바꿈만 정리했고 내부 호스트명을 일반화했다.

## 폴더 구성

| 폴더 | 내용 |
| --- | --- |
| `agents/` | 에이전트 정상·장애·공격 입력·상담 통합 시험 |
| `data-refresh/` | 외부 API·DB 조회, 일일 수집·임베딩 예약 실행 |
| `ec2-recovery/` | 실제 EC2 장애 주입·자동 복구·재검증 |
| `cicd/` | 단위 시험, CI 실패 차단, 이미지·배포 결과 |
| `notifications/` | SNS 알림 수신 기록과 공개 가능한 캡처 |
| `provenance/` | 기여 이력과 제출 코드 동일성 근거 |

파일 경로는 이 폴더를 기준으로 한다. 여러 영역을 함께 검증한 기록은 한 곳에 보관하고 관련 보고서에서 링크한다.

| 사례 | 종류 | 주요 파일 |
| --- | --- | --- |
| AG-N1 | 합성 공고 + 실제 LLM 정상 협업 | [normal.json](agents/normal.json) |
| AG-R1 | 시험용 첫 조회 오류 후 복구 | [transient_lookup.json](agents/transient_lookup.json) |
| AG-R2 | 시험용 지속 조회 실패·부분 안내 | [persistent_lookup.json](agents/persistent_lookup.json) |
| AG-R3 | 시험용 검증 함수 장애·부분 안내 | [verifier_outage.json](agents/verifier_outage.json) |
| AG-S1 | 실제 LLM 공격 입력 1건 | [prompt_injection.json](agents/prompt_injection.json) |
| AG-D1 | 실제 공고 DB 읽기·LLM | [live_database.json](agents/live_database.json) |
| AG-C1 | 메모리 인증/저장 fixture + 실제 DB/LLM 대화 | [chat-flow-checks.json](agents/chat-flow-checks.json) |
| DATA-R1 | DB 건수·벡터 잔여·기관 API 각 1건 조회 | [data-read-checks.json](data-refresh/data-read-checks.json) |
| OPS-R1 | 실제 EC2 장애·자동 복구·ready·분산 재개 | [ec2-recovery-summary.json](ec2-recovery/ec2-recovery-summary.json) |
| CI-M1 | 동일 커밋 Linux 검사·이미지·배포·알림 | [ci-native-linux-and-image.json](cicd/ci-native-linux-and-image.json), [배포 결과](data-refresh/schedule-fix-evidence.json) |
| CI-N1 | 임시 PR 실패 → 제거 후 성공 → 머지 없이 종료 | [실패 기록](cicd/ci-and-service-checks.json), [성공](cicd/ci-positive.json), [종료](cicd/ci-pr-final.json) |
| SCHED-E1 | 지연된 실제 예약 성공·중복 방지 | [schedule-fix-evidence.json](data-refresh/schedule-fix-evidence.json) |
| SCHED-P1 | 가까운 시각 실제 예약 시험·원복 | [live-schedule-probe-result.json](data-refresh/live-schedule-probe-result.json) |
| TEAM | 사용자 확인 계정·main 작성 이력 | [contribution-history.json](provenance/contribution-history.json) |

## 실제 EC2 연속 증거

1. [시험 전 JSON](ec2-recovery/ec2-recovery-baseline.json) · [TXT](ec2-recovery/ec2-recovery-baseline.txt)
2. [장애 주입·api-2 응답 JSON](ec2-recovery/ec2-recovery-fault.json) · [TXT](ec2-recovery/ec2-recovery-fault.txt)
3. [watchdog JSON](ec2-recovery/ec2-recovery-watchdog.json) · [TXT](ec2-recovery/ec2-recovery-watchdog.txt)
4. [복구 후 컨테이너·분산 JSON](ec2-recovery/ec2-recovery-postcheck.json) · [TXT](ec2-recovery/ec2-recovery-postcheck.txt)
5. [api-1 직접 ready·HTTP 200](ec2-recovery/ec2-recovery-final-readiness.txt)
6. [메일 수신 전사](notifications/sns-email-receipt-evidence.json) · [공개 가능한 수신 목록 캡처](notifications/sns-inbox-receipt.png)

실제 장애는 사용자가 EC2에서 실행했고, 검증자는 제공받은 터미널 출력·메일 캡처를 보관·전사했다. EC2에 직접 접속해 실행한 것처럼 표시하지 않는다. 최종 ready 명령의 정확한 시각과 SIGSTOP 전달 순간은 별도 측정되지 않았다.

## 해석과 공개 범위

- `passed=true`는 기대한 안전한 동작 충족 여부이며, partial 사례의 장애 원인까지 해결됐다는 뜻은 아니다.
- 실제 운영 데이터 조회, 합성 공고, 오류 주입, 인증/저장 fixture를 각 사례의 mode로 구분한다.
- 예약 SCHED-P1은 실패/미확인 사례를 그대로 보관한다. 수동 성공으로 대체하지 않았고 반복 예약 신뢰성을 확정하지 않았다.
- 외부 Actions 링크는 비공개 운영 저장소 접근 권한이 필요하다. 제출본에는 필요한 줄·결과를 추출해 보관했다.
- 메일 상세 원본은 이메일·해지 링크 때문에 제외했다. 사용자가 공개를 승인한 수신 목록은 시각적으로 확인해 개인 주소·해지 링크가 없음을 확인한 뒤 포함했다.
- 비밀값·실제 사용자 상담 원문·회원 정보·세션 토큰을 포함하지 않는다. 과거 증거 파일을 새 실행 결과로 덮어쓰지 않는다.
