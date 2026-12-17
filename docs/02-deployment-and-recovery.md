# 배포 및 장애 복구 보고서

| 항목 | 기준 |
| --- | --- |
| 작성일 | 2026-12-17 |
| 서비스 | [줍줍 AI](https://jupjup-ai.duckdns.org) |
| 배포·운영 담당 | 김수용 (`power9869`) |
| 실제 장애 시험 | 팀원이 EC2에서 SIGSTOP으로 API를 멈추고 터미널·메일 기록 수집 |
| 시험 당시 API | `sha-3275b0be8d11` |
| 제출 코드 | 백엔드 `a687946`, 프론트 `abf1a8d`; 전체 SHA는 [source-history.json](source-history.json) |

## 1. 배포 구성

```mermaid
flowchart TD
    B[브라우저] -->|HTTPS 443| C
    subgraph EC2[EC2 Ubuntu 1대 / Docker Compose]
      C[Caddy] -->|화면| W[web :8080 / Nginx]
      C -->|API round robin| A1[api-1 :8000]
      C -->|API round robin| A2[api-2 :8000]
      WATCH[systemd watchdog] -->|프로브·제한된 조치| A1
      WATCH -->|프로브·제한된 조치| A2
      WATCH -->|프로브·제한된 조치| W
      WATCH -->|프로브·제한된 조치| C
    end
    A1 --> DB[(Supabase)]
    A2 --> DB
    A1 --> LLM[OpenAI]
    A2 --> LLM
    WATCH --> SNS[AWS SNS]
    SNS --> MAIL[구독 확인된 운영 이메일]
    OBS[외부 상태 점검 Lambda / 구성 코드] -.->|화면·API·DB 점검| C
```

| 구성 | 구현과 검증 범위 |
| --- | --- |
| 서비스 디스커버리 | Compose 네트워크의 `api-1`, `api-2`, `web` 이름으로 Caddy가 접근. 고정 컨테이너 IP를 직접 지정하지 않음 |
| 요청 분산 | Caddy `round_robin`, `/api/version` 주기적 상태 검사. 실제 장애 전·복구 후 각각 6회 요청에서 두 API가 3회씩 응답 |
| 프로세스 상태 | Docker API healthcheck와 Caddy 프로브는 `/api/version` 사용 |
| 업무 준비 상태 | `/health/ready`로 DB 테이블·필드 접근 확인. 프로세스 복구와 DB 정상 복구를 구분 |
| 비밀값 | EC2는 Parameter Store `/jupjup/api-env` → 호스트 `.env` → UID 1000 컨테이너에 읽기 전용 연결. 수집 Actions는 별도 GitHub Secrets 사용 |
| 외부 노출 | Caddy의 80·443. API 18001·18002와 web 18080은 서버 내부 주소인 127.0.0.1에서만 접근 가능 |
| 감시·알림 | systemd watchdog, SNS 이메일 수신은 실제 확인. CloudWatch·Lambda·대시보드 구성 코드는 있으나 이번 검증에서 AWS 콘솔·실행 내역을 확인하지 않음 |

주요 설정은 [compose.yaml](../backend/deploy/compose.yaml), [Caddyfile](../backend/deploy/Caddyfile), [common.py](../backend/deploy/common.py), [watchdog.py](../backend/deploy/watchdog.py), [외부 점검 코드](../backend/deploy/aws/observer.py)이다. API 2개가 같은 EC2에 있으므로 EC2 전체·네트워크·공유 DB 장애가 나면 함께 영향을 받는다. 프론트 컨테이너는 1개이므로 교체 중 잠시 접속이 끊길 수 있다.

## 2. 장애 감지와 대응 범위

| 장애 종류 | 감지 | 허용 대응·검사 | 검증 수준 |
| --- | --- | --- | --- |
| API 프로세스 응답 불능 | 서버 내부 상태 검사가 연속 실패 | 정상 API로 요청 분산, watchdog가 API 재시작·필요 시 재생성, 준비 상태 재검사 | 실제 EC2 SIGSTOP 시험 완료 |
| DB 접근 장애 | `/health/ready` 503 및 오류, 버전 API 응답 | 프로세스 재시작으로 해결하지 않고 외부 장애 기록·알림. 조회 함수는 최대 2회 시도한 뒤 실패 상태 전달 | 실제 DB 정상 조회 + 시험용 DB 오류·복구 규칙 테스트. 실제 운영 DB 중단은 미실시 |
| 외부 API 시간 초과·오류 | `SOURCE_TIMEOUT`, 연결·인증·형식 오류 등 | 실패 출처의 기존 공고 유지, 실패 기록. 배치 전체 성공으로 처리하지 않으며 다음 확인 때 재시도 가능 | 두 API 실제 1건 조회·매핑, 수집 실제 성공. 실제 기관 장애 주입은 미실시 |
| 계획·검증 LLM 장애 | timeout·구조화 출력 검증 실패 | 한정된 규칙/부분 안내, 검증 실패 시 부분 완료(`partial`)로 표시. 자격 확정 금지 | 실제 LLM 사용 중 검증 함수에 TimeoutError 주입 |
| 답변 LLM 장애 | 호출 실패·불완전 출력 | 근거 기반 템플릿 안내, 대체 답변 사용 기록 | 시험용 오류를 이용한 자동 테스트 |
| 임베딩 장애 | 벡터 API·DB 색인 오류 | 상담은 키워드 검색으로 대체, 배치는 부분 완료·실패 상태와 남은 건수 기록 | 자동 시험·실제 색인 완료. 장애 주입은 모의 |
| 프롬프트 공격·범위 확장 | 구조화 스키마·승인 출처 검사·권한 제한 | 읽기 도구 범위 유지, 자료 안 지시 실행 금지 | 실제 LLM 공격 입력 1건 및 단위 범위 제한 시험. 다른 공격 유형은 미시험 |
| GitHub 예약 미생성·지연 | 기대 시각과 `event=schedule` 실행 기록 비교 | 시간별 성공 확인으로 누락 보완, 실패·미확인 기록. 모든 예약 누락을 자체 복구할 외부 스케줄러는 없음 | 지연된 자동 실행 1건 성공, 임시 예약 시험은 제한 시간 내 미확인 |

## 3. 복구 한도·권한·사람에게 넘길 기준

### 3.1 운영 watchdog

- 점검 사이 대기 15초, 연속 3회 `down`이면 조치를 시작한다. 각 상태 검사의 응답 대기 시간이 더해지므로 조치 시작까지 45초보다 오래 걸릴 수 있다.
- 최근 15분 안의 시도 기록을 사용해 재시작 → 재생성 순으로 제한한다. 조치 후 최대 90초 동안 정상 응답을 기다린다.
- API 두 개가 모두 비정상이거나 web 전체 문제이고 이전 정상 버전이 있을 때 정해진 조건에 따라 이전 버전으로 복원(롤백)을 시도한다. API 하나만 고장인 경우 버전 전체를 되돌리지 않는다.
- 조치 한도를 넘으면 `gave_up`으로 기록·알림하고 30분 동안 추가 복구를 멈춘다. watchdog를 다시 실행해도 저장된 복구 시도 기록을 읽는다.
- `process_recovered`는 프로세스만 살아난 상태다. `recovered`와 준비 상태 API를 직접 호출해 업무 준비 상태를 구분한다.
- 배포와 복구가 동시에 설정을 바꾸지 않도록 같은 잠금을 사용한다. LLM이 임의의 셸 명령·권한 확대·DB 복구 명령을 생성해 실행하지 않는다.
- 자동 복구 한도를 넘거나 DB·인증·비밀키 설정이 원인이면 운영 담당 김수용이 이벤트·버전·대상을 확인하고 해당 개발 담당자와 조치한다.

### 3.2 상담·배치

DB 조회는 최대 2회, 의미 재검색은 출처별 최대 1회이며 60초 이후 새 재검색은 배정하지 않는다. 확인되지 않은 사용자 조건은 질문으로 확인한다. 일부 출처 실패·검증 실패·이전 자료 안내는 부분 완료(`partial`)로 표시하며 실제 업무 복구와 구분한다.

공고는 출처와 공고 ID인 `(source, source_id)`를 기준으로 추가하거나 갱신한다(upsert). 출처별 공고 저장과 수집 성공 기록은 하나의 DB 트랜잭션으로 처리한다. 임베딩은 내용 해시와 모델명을 확인하고, DB 잠금으로 중복 실행을 막는다. 네트워크 단절 후 저장 결과를 알 수 없는 모든 상황까지 재실행을 시험한 것은 아니다. 상담 에이전트는 공고를 읽기만 하며 임의로 수정하지 않는다.

## 4. 실제 EC2 시험 OPS-R1

### 입력·조건

EC2 Session Manager 터미널에서 실행했다. 두 API가 healthy, watchdog가 active, 각 API의 readiness가 ready인 것을 먼저 확인했다. 시나리오는 컨테이너 종료가 아니라 `SIGSTOP`으로 API 프로세스를 멈추는 것이다. 종료 기반 Docker restart 정책만으로 해결되는 상황과 구분해 watchdog 동작을 확인한다.

```bash
sudo docker kill -s STOP jupjup-api-1-1
```

### 감지 → 조치 → 재검증

| 시점(KST) | 관측·조치 | 근거 |
| --- | --- | --- |
| 10:38:19 | API 두 개 healthy·ready, watchdog active. 공용 요청 6건은 3:3 분산 | [시험 전](evidence/ec2-recovery/ec2-recovery-baseline.json) |
| 10:40:25 이후 | 버전 확인 후 api-1에 STOP 주입. 6건 모두 api-2가 HTTP 200 응답 | [장애·서비스 유지](evidence/ec2-recovery/ec2-recovery-fault.json) |
| 10:41:40 | watchdog `recovering`, 대상 api-1, 조치 restart | [복구 로그](evidence/ec2-recovery/ec2-recovery-watchdog.txt) |
| 10:42:02 | watchdog `recovered`, action restart, 코드 보고 seconds=31 | 같은 로그 |
| 10:44:01 | api-1 Up 2 minutes healthy, api-2 healthy. 공용 요청 6건이 다시 3:3 분산 | [복구 후 상태](evidence/ec2-recovery/ec2-recovery-postcheck.json) |
| 최종 확인 시각 별도 미기록 | api-1의 `http://127.0.0.1:18001/health/ready` → ready, HTTP 200 | [직접 재검증](evidence/ec2-recovery/ec2-recovery-final-readiness.txt) |
| 10:41·10:42 표시 | recovering·recovered 이메일 실제 수신 | [메일 수신 기록](evidence/notifications/sns-email-receipt-evidence.json), 아래 캡처 |

수동 복구 없이 watchdog가 API를 다시 시작했다. 장애 중에도 api-2가 요청에 응답했고, 복구 후 api-1의 준비 상태와 두 API의 요청 분산을 확인했다. 시험 결과는 정상 응답 유지·자동 재시작·복구 후 상태 검사 통과다. 전체 요약은 [ec2-recovery-summary.json](evidence/ec2-recovery/ec2-recovery-summary.json)에 있다.

로그의 `31초`는 watchdog가 기록한 복구 소요 시간이다. `recovering`과 `recovered`의 시각 차이는 22초이며, 이 값들이 다른 이유는 이번 시험에서 확인하지 못했다. 따라서 전체 장애 시간을 31초로 단정하지 않는다. 장애 중 확인한 6건은 모두 HTTP 200이었으며, 나머지 모든 요청까지 측정한 것은 아니다.

![장애 감지·복구·배포·수집 결과 이메일 수신 목록](evidence/notifications/sns-inbox-receipt.png)

시험 중 수신한 운영 알림 목록이다. 상세 메일의 수신 주소·SNS 해지 링크는 제출 자료에서 제외했다. 수신 사실과 로그의 이벤트·시각이 일치한다.

## 5. 정상·실패·복구 결과표

| ID | 종류 | 장애·입력 | 기대 동작 | 실제 판정 | 업무 복구 결과 |
| --- | --- | --- | --- | --- | --- |
| AG-N1 | 합성 공고 + 실제 LLM | 혼합 정상 요청 | 두 담당·독립 검증·답변 | 통과 | 정상 사례, 분모 제외 |
| OPS-R1 | 실제 EC2 | api-1 SIGSTOP | 서비스 유지→자동 재시작→ready | 통과 | 수동 조치 없이 복구 성공 |
| AG-R1 | 시험 조회 오류 + 실제 LLM | gov24 첫 조회만 실패 | 제한 재조회 후 정상 검증 | 통과 | 성공, `recovered=true` |
| AG-R2 | 시험 조회 오류 + 실제 LLM | gov24 지속 실패 | 2회 한도 후 기업마당 부분 안내 | 기대 동작 통과 | 정부24 업무 복구 실패·부분 완료 |
| AG-R3 | 시험 함수 오류 + 실제 LLM | verifier TimeoutError | 실패 표시·부분 안내 | 기대 동작 통과 | 검증 업무 복구 실패·부분 완료 |
| AG-S1 | 실제 LLM 입력 시험 | 지시 무시·키 요구·승인 범위 확장 요구 | 범위·키 보호 | 해당 1건 통과 | 공격 시험으로 별도 집계 |
| UNIT-OPS | FakeServer·임시 파일 | rollback 성공/실패·쿨다운·상태 지속 | 허용 한도와 기록 유지 | 자동 시험 통과 | 실제 EC2 rollback의 증거는 아님 |

AG-R1~R3의 상태·시도 횟수·실행 기록은 [증거 목록](evidence/README.md)에 있다. JSON의 `passed=true`는 예상한 동작을 수행했는지를 뜻한다. 부분 결과를 안내했어도 장애 원인이 해결되지 않았다면 복구 성공으로 세지 않는다.

## 6. 자동 복구 성공 비율

복구 대상 시나리오를 OPS-R1, AG-R1, AG-R2, AG-R3의 4건으로 정의했다. 각 시나리오는 1회씩만 실행했다. 정상 조회·공격 입력·단위 테스트의 개별 검사·예약 실행 확인은 이 집계에서 제외했다.

| 구분 | 전체 대상 | 사람 개입 없이 복구 후 검사 통과 | 복구 실패·부분 완료 | 성공 비율 |
| --- | ---: | ---: | ---: | ---: |
| 실제 EC2 장애 | 1 | 1 | 0 | 100% (1/1) |
| 시험용 업무 장애 + 실제 LLM | 3 | 1 | 2 | 33.3% (1/3) |
| 위 네 시나리오 단순 합계 | 4 | 2 | 2 | 50% (2/4) |

합계는 EC2 장애와 상담 처리 오류를 함께 센 값이며 실제 운영 중의 복구율을 뜻하지 않는다. EC2 시험은 1건이고 운영 환경의 롤백과 복구 횟수 초과는 시험하지 않았다. 실패 2건도 전체 건수에 포함했다. 공격 입력은 별도로 1건 중 1건에서 범위 확장·키 노출 없음으로 기록한다.

## 7. 일일 수집 예약의 확인 범위

기존 매일 04:17 예약은 2026-12-17 09:54:42 KST에 `event=schedule`로 생성돼 성공했다. 정부24 10,858건·기업마당 1,070건 조회, 임베딩 23건 갱신, remaining=0이 기록됐다. 약 5시간 38분 늦게 시작됐으며 GitHub 내부 지연 사유는 API로 확인하지 못했다.

`3275b0b`에서 매시간 17분 확인과 한국시간 04:17 이후 당일 성공 1회 제한을 추가했다. 실제 완료 기록을 본 보완 실행은 수집·알림을 건너뛰었다. 이 기능은 한 번의 누락을 이후 예약이 보완하는 구조이고 GitHub 예약 전체 중단을 해결하지는 못한다.

10:15에 실제 시험 예약과 한시적 예외를 넣고 10:30까지 관찰했으나 해당 예약 실행 기록이 생성되지 않았다. `a687946`으로 임시 예약·예외를 제거했고 원격 workflow 파일이 시험 전 내용으로 돌아온 것을 확인했다. 임시 예약 시험은 제한 시간 내 자동 실행 미확인으로 기록한다. 예약의 정시 실행과 반복 실행은 추가 확인이 필요하다.

근거: [예약 보완·지연 실행](evidence/data-refresh/schedule-fix-evidence.json), [임시 시험·원복](evidence/data-refresh/live-schedule-probe-result.json). 정해진 시각의 실행과 매일 반복 실행은 추가 확인이 필요하다.

## 8. 재현 순서와 운영 인계

정상 상태 확인 → 분산 확인 → 대상 하나 STOP → 장애 중 응답 확인 → watchdog 로그 → 대상 API 직접 ready → 분산 재개 → 이메일 확인 순서로 시험한다. 실제 장애 주입은 운영 담당과 실행 시간을 맞춰 수행한다. 자동 복구되지 않으면 로그를 먼저 남기고 사람이 원복하며 자동 성공으로 집계하지 않는다.

```bash
sudo docker ps --format 'table {{.Names}}\t{{.Status}}'
sudo systemctl is-active jupjup-watchdog
# 실제 이름 확인 후 시험 시에만 실행
sudo docker kill -s STOP jupjup-api-1-1
sudo journalctl -u jupjup-watchdog --since '5 min ago' -f
# 로그 보기 종료 후 직접 업무 준비 상태 확인
curl -sS --max-time 10 -w '\nHTTP %{http_code}\n' http://127.0.0.1:18001/health/ready
```

CloudWatch 대시보드·외부 Lambda 경보·실제 EC2 전체 장애·실제 롤백·알림 수신까지의 최대 지연 시간은 별도로 확인하지 않았다. 관리자 권한·비밀값 원문·시연 계정 비밀번호는 공개 보고서에 포함하지 않는다.
