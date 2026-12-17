# 파이프라인 구현 결과 보고서

| 항목 | 내용 |
| --- | --- |
| 작성일 | 2026-12-17 |
| 배포 담당 | 김수용 (`power9869`) |
| 일일 자동 수집·임베딩 갱신 구현 담당 | 김민철 (`joel10195`) |
| 실제 실행 위치 | 기존 프론트·백엔드 운영 저장소의 GitHub Actions |
| 제출 저장소 | 코드·이력·증거 보관용. Actions 비활성화·비밀키는 운영 저장소에서만 관리 |
| 배포 확인 버전·실행 번호 | 백엔드 `3275b0b`, 실행 `49946038906` |
| 최신 제출 백엔드 | `a687946`; `3275b0b`와 파일 내용 동일 ([비교 결과](evidence/provenance/source-equivalence.json)) |

## 1. 변경부터 알림까지의 실행 흐름

```mermaid
flowchart TD
    PR[운영 저장소 PR] --> TEST[Ubuntu 자동 시험]
    PR --> PRRESULT[PR 결과 확인 / 배포 없음]
    MAIN[운영 main 코드 변경] --> TEST
    TEST -->|실패·시간 초과| BLOCK[배포 job 미실행]
    TEST -->|성공 + main push| BUILD[Docker 이미지 빌드]
    BUILD --> ECR[ECR에 커밋 태그 이미지 push]
    ECR --> SSM[SSM 고정 배포 문서 실행]
    SSM --> PREFLIGHT[새 이미지 사전 실행·DB 조회 검사]
    PREFLIGHT -->|통과| REPLACE[API 순차 교체]
    REPLACE --> VERIFY[공개 HTTPS·업무 조회·버전 확인]
    VERIFY -->|성공| RECORD[정상 버전 기록]
    PREFLIGHT -->|실패| STOP[교체 전 중단 / 기존 버전 유지]
    VERIFY -->|실패| UNDO[이전 이미지·환경 복원 후 검사]
    BLOCK --> NOTIFY[SNS 결과 알림]
    RECORD --> NOTIFY
    STOP --> NOTIFY
    UNDO --> NOTIFY
```

원본 workflow는 [백엔드 deploy.yml](../backend/.github/workflows/deploy.yml), [프론트 deploy.yml](../frontend/.github/workflows/deploy.yml)이다. 제출 폴더 안의 파일은 당시 운영 구현을 보관한 것으로, 모노레포 루트에서 그대로 실행되는 설정은 아니다.

| 단계 | 구현 | 실제 확인 |
| --- | --- | --- |
| 변경 이벤트 | PR, main push, 수동 workflow. 문서만 변경한 push는 경로 필터로 생략 | 원본 main 성공·임시 PR 실패/성공 기록 |
| 백엔드 검사 | uv 0.13.13, Python 3.11, `uv sync --locked`, unittest discover | 223개 Ubuntu 시험 성공 |
| 프론트 검사 | Docker 빌드 안에서 `npm ci`·`npm test`·`npm run build` | 11개 시험·실제 이미지 빌드 성공 |
| 인증 | AWS OIDC로 유효기간이 짧은 임시 인증 정보 사용. 영구 AWS Access Key를 GitHub에 저장하지 않음 | 성공한 배포·알림 job으로 연결 경로 확인 |
| 이미지 | ECR `jupjup-api`, `jupjup-web`; `sha-커밋앞12자리` 태그 | API 이미지 태그·내용 해시·실행 중 버전 확인 |
| 서버 배포 | SSM `jupjup-deploy`가 `/opt/jupjup/release.py` 실행 | 실제 배포 성공 로그·이메일 |
| 배포 후 검사 | 사이트·ready·실제 혜택 조회·버전 일치 | workflow 성공 및 공개 HTTP 검사 |
| 결과 알림 | 앞 단계의 성공·실패와 관계없이 알림 작업 실행, SNS `jupjup-alerts` | 성공 메일 실제 수신 |

백엔드는 api-1 교체·검증 후 api-2를 교체한다. 배포와 복구는 서버 잠금으로 동시에 설정을 바꾸지 않도록 조정한다. 이미지·권한·DB가 준비되지 않으면 사전 검사에서 멈추고, 교체 후 검사 실패는 이전 버전 복원을 시도한다.

## 2. 같은 커밋의 시험·이미지·배포·알림 연결

| 근거 | 값 |
| --- | --- |
| 커밋 | `3275b0be8d11203ff9a712e0788d823cc4d319ba` |
| 실행 | [49946038906](https://github.com/joel10195/aio-03-p3-1team-backend/actions/runs/49946038906) |
| 시험 | `Ran 223 tests in 3.100s` (Ubuntu Actions 로그) |
| 이미지 태그 | `sha-3275b0be8d11` |
| ECR push digest | `sha256:ed73e1e2f90b9d926633ef30529045de630fd592c88f7788c1234b4c2d836587` |
| 실행 중 API | `/api/version` → `sha-3275b0be8d11` |
| 배포 결과 | test·deploy·notify 모두 success |
| 실제 알림 | `release_verified`, `api CI/CD: test=success deploy=success` 메일 수신 |

[선별한 원본 로그](evidence/cicd/ci-native-linux-and-image.json)는 시험 건수와 Docker push digest를 보존한다. [배포·상태 확인 결과](evidence/data-refresh/schedule-fix-evidence.json)의 `ci_deploy`와 `production_http`, [메일 수신 기록](evidence/notifications/sns-email-receipt-evidence.json)을 같은 커밋으로 연결할 수 있다. 이미지를 구별할 수 있도록 태그와 내용 해시(digest)를 함께 기록했다. 이미지 서명은 이번 시험에 포함하지 않았다.

프론트 `abf1a8d`의 실행 [49685004734](https://github.com/joel10195/aio-03-p3-1team-frontend/actions/runs/49685004734)도 시험·배포·알림 성공이다. 당시 프론트 시험은 11건 모두 통과했고 공개 `/version`에서 `sha-abf1a8dd7c8f`를 확인했다. [실행 요약](evidence/cicd/ci-and-service-checks.json)에 기록했다.

운영 저장소는 비공개여서 위 링크에 접근 권한이 필요하다. 평가용 제출 저장소에는 필요한 로그 줄·JSON·이메일 수신 목록을 함께 보관해 운영 저장소 권한 없이도 결과를 읽을 수 있게 했다.

## 3. 실패 시 배포 미실행 시험

운영 main을 수정하지 않는 임시 Draft PR [#12](https://github.com/joel10195/aio-03-p3-1team-backend/pull/12)를 만들었다. 실패하도록 만든 단위 시험 1개를 추가하고, 그 시험만 제거해 정상 경로를 다시 검증했다.

| 단계 | 커밋·실행 | 판정 |
| --- | --- | --- |
| 의도적 실패 | `126e3fe` / [49942996839](https://github.com/joel10195/aio-03-p3-1team-backend/actions/runs/49942996839) | 총 210개 중 주입 시험 1개 실패, test=failure, deploy·notify=skipped |
| 시험 원복 | `a062e3c` / [49943437459](https://github.com/joel10195/aio-03-p3-1team-backend/actions/runs/49943437459) | test=success, PR이므로 deploy·notify=skipped |
| 정리 | PR closed·merged=false, 시험 브랜치 삭제 | 운영 main에 실패 시험 미반영 |

[실패 로그·job 상태](evidence/cicd/ci-and-service-checks.json), [정상화 결과](evidence/cicd/ci-positive.json), [PR 종료 상태](evidence/cicd/ci-pr-final.json)가 근거다. 실패 테스트 문구는 `Intentional failure for CI gate verification`이며 실패 건수가 정확히 1개였음을 확인했다.

PR은 원래 배포 대상이 아니므로 이 기록은 PR 실패 경로를 실제 실행한 증거다. main에서 테스트 실패 시 배포가 시작되지 않는 설정은 `deploy.needs: test`와 작업 조건으로 확인했고, 운영 main에 일부러 실패 코드를 올리는 시험은 하지 않았다. 서버 사전 검사·실패 복원 정책은 모의 자동 시험으로 확인했다.

## 4. 단위·통합 시험 범위

코드 줄 단위의 테스트 비율은 측정하지 않았다. 대신 아래 표에 테스트한 기능과 통과 기준을 정리했다. 테스트 건수만으로 모든 기능의 정상 동작을 판단하지 않는다.

| 범위 | 검사 자료·기준 | 결과·한계 |
| --- | --- | --- |
| 인증·사용자 분리 | 테스트용 토큰·사용자별 데이터 접근 검사 | 자동 시험 통과. 실제 브라우저 로그인부터 저장까지의 전체 흐름은 미시험 |
| 대화 | 주제 확인·누락 조건·모호한 지역명·후속 질문·전체 건수·모두 보기 | 자동 시험 및 실제 DB/LLM 대화 흐름 통과 |
| 에이전트 협업 | 출처별 역할·검증 피드백·재검색 한도·범위 검증 | 자동 시험 통과. 실제 LLM 정상 실행에서 네 역할 모두 LLM 판단 확인 |
| 검색 | 지역·분야·대상 조건, 키워드/벡터 결합, 키워드 폴백 | 자동 시험·실제 공고 읽기 확인. 모든 공고의 추천 품질을 수작업 평가한 것은 아님 |
| 수집·색인 | 출처별 트랜잭션, 페이지 한도, 오류·부분 완료, 해시, 잔여 건수 | 자동 시험과 실제 수집 성공. 과거 공고 본문 전체는 보관하지 않음 |
| 배포·복구 | 가상 서버(FakeServer)·임시 파일로 재시작·롤백·횟수 제한·기록 유지 | 자동 시험 통과, 실제 단일 API 복구 별도 확인 |
| 예약 보완 | 한국시간 경계·오늘 성공 판정·지연 후 보완·중복 방지·실행 기록 조회 오류 | 새 자동 시험 14개 통과. 실제 예약 반복 안정성 미확인 |
| 프론트 소득 | 넓은 구간을 세부 코드로 임의 확정하지 않음·저장/재접속·기존 코드 정리 | Node 시험 11개 통과. 화면 전체를 처음부터 끝까지 확인한 테스트는 아님 |

기존 백엔드 테스트 209개의 이름은 [실행 로그](evidence/cicd/backend-209-tests.log)에, 최신 223개 Ubuntu 결과는 [같은 커밋의 로그](evidence/cicd/ci-native-linux-and-image.json)에 있다. Windows에서 Linux 전용 OS 호출을 대체한 로컬 결과와 실제 Ubuntu CI 결과를 구분했다.

실제 기관 API는 정부24·기업마당 각각 1건 조회·매핑을 확인했다. 상담 통합은 실제 공고 DB·실제 LLM을 사용하되 인증·대화 저장을 메모리에 격리했다. 모의 공고/오류는 장애 상태를 재현하는 데 사용했으며 실제 기관 장애로 표시하지 않았다. 데이터 출처·모델 사용량·요청 ID는 [증거 인덱스](evidence/README.md)에서 확인한다.

## 5. 결과 분류와 배포 복원

| 종료 코드 | release.py 의미 | 후속 처리 |
| --- | --- | --- |
| 0 | 새 버전 실제 검사 성공 | 정상 버전 기록·결과 알림 |
| 2 | 교체 전에 중단 | 기존 버전 유지·원인 확인 |
| 3 | 배포 실패 후 이전 버전 검사 성공 | 복원 성공 기록·담당자 확인 |
| 4 | 배포 실패·이전 버전 복원도 실패 | 즉시 사람에게 인계 |

코드에 구현한 자동 롤백 절차와 사람이 이전 이미지를 직접 배포하는 것은 구분한다. 이번 실제 EC2 시험에서는 watchdog가 API를 재시작했다. 이전 버전으로 되돌리는 롤백은 실행하지 않았다. 배포 실패에 대한 실제 운영 롤백·롤백 실패의 이메일 수신은 이번 시험에서 확인하지 않았다.

## 6. 일일 데이터 갱신 파이프라인

구현 담당: 김민철 (`joel10195`) — 매일 자동 수집·임베딩 갱신, 당일 중복 실행 방지, 예약 지연 시 재확인 로직을 구현했다.

```mermaid
flowchart TD
    S[매시간 17분 GitHub schedule] --> G[한국시간·오늘 완료 기록 확인]
    M[수동 실행 / force 선택 가능] --> G
    G -->|04:17 전 또는 오늘 성공| SKIP[수집·알림 생략]
    G -->|04:17 이후 성공 없음| COL[정부24·기업마당 페이지 수집]
    COL --> UPSERT[Supabase 출처별 upsert]
    UPSERT --> EMB[해시가 바뀐 공고만 임베딩]
    EMB --> REMAIN[미색인 remaining 확인]
    REMAIN --> RESULT[성공·부분 완료·실패 기록]
    RESULT --> SNS[SNS 알림]
    G -->|조회 오류| FAIL[확인 실패·알림 / 임의 재수집 안 함]
```

[daily-refresh.yml](../backend/.github/workflows/daily-refresh.yml), [완료 여부 판정](../backend/ci/daily_refresh_gate.py), [수집·색인](../backend/app/features/collection/refresh.py)이 구현 파일이다. 완료 여부 확인 단계(gate)는 GitHub 실행 기록을 읽고, 실제 API·DB 키는 수집 단계에서만 사용한다. 수집은 GitHub Secrets로 직접 DB·기관·OpenAI에 연결하며 EC2를 거치지 않는다. SNS 알림 job만 기존 AWS OIDC 권한을 사용한다.

GitHub 동시 실행 제한과 DB 잠금으로 중복 수집을 막는다. 완료 판정은 전체 workflow가 아니라 `refresh` job의 성공을 확인하므로 알림만 실패한 경우 수집을 중복 수행하지 않는다. 부분 완료·실패·시간 초과는 성공으로 세지 않는다. 실행 기록 조회 실패는 실패로 알리고 임의로 실행하지 않는다. 당일 수집이 한 번 성공하면 이후 예약에서는 실행 기록만 확인하고 외부 API 수집과 임베딩을 생략한다. 이때도 확인 작업의 GitHub 실행 시간은 사용한다.

| 실제 확인 | 결과 |
| --- | --- |
| 12/16 수동 실행 | 성공. 공고 임베딩 1,077건 생성/갱신 기록 |
| 12/17 기존 예약 | 04:17 예정, 09:54:42 KST 지연 시작. 두 출처 수집·임베딩 23건 갱신·remaining 0·메일 성공 |
| 수정 후 보완 판정 | `49946060117`에서 오늘 성공을 확인해 수집·알림 생략 |
| 10:15 임시 예약 시험 | 10:30까지 해당 실행 기록 없음. 시험 통과로 기록하지 않음 |
| 원복 | `a687946`으로 한시적 cron·강제 예외 제거, 원격 파일이 시험 전 내용으로 복원된 것을 확인 |

이 배치는 배포 workflow와 별개다. 매일 정해진 시각에 실행되는지 반복 시험하지 않았으며, GitHub의 예약 생성 자체가 지연·누락되면 시간별 보완도 지연될 수 있다. 별도 스케줄러는 사용하지 않는다. GitHub에서 예약 실행을 시작하지 않으면 알림 작업도 실행되지 않는다. 따라서 수집이 시작되지 않은 상황을 감지하는 외부 감시·지연 알림은 추가 구현이 필요하다.

## 7. 알림·담당자·실행 증거

| 상황 | 채널·정보 | 실제 확인 수준 |
| --- | --- | --- |
| main 검사·배포 결과 | SNS: 커밋, test/deploy 결과, 실행 링크 | 성공 수신 확인. main 고의 실패·시간 초과 알림은 미시험 |
| 실제 서버 복구 | SNS: 대상, 시각, 조치, 복구 결과 | recovering·recovered 실제 수신 확인 |
| 수집 결과 | SNS: 결과와 Actions 실행 링크 | 지연된 자동 실행 성공 메일 확인 |
| 확인 job 실패 | SNS: gate 실패·수집 skipped | 실패 경로 구성·단위 검증, 실제 오류 알림 수신 미시험 |

1차 운영 담당은 김수용이며, 자동 복구로 해결되지 않으면 발생 시각·대상·버전·오류 코드·직전 조치를 확인하고 관련 담당자에게 전달한다. 상세 수신자 주소는 제출하지 않는다. SNS 장애 시 다른 채널로 자동 전환하는 구성은 없다.

![SNS 운영 알림의 실제 수신 목록](evidence/notifications/sns-inbox-receipt.png)

## 8. 제출·운영 분리와 재현

제출 저장소는 Actions를 비활성화했고 루트에 실행용 workflow가 없다. 비밀키도 옮기지 않았다. 운영 저장소의 코드·예약 설정은 그대로 유지했다. 원본 커밋과 제출 코드 버전은 [source-history.json](source-history.json)에 있다.

```bash
# backend/ — Linux 또는 WSL
uv sync --locked
uv run --locked python -m unittest discover -s tests
# frontend/
npm ci
npm test
npm run build
```

실제 DB·LLM·외부 API 사용 시험은 별도 키·권한과 비용이 필요하다. [재현 도구 안내](tools/README.md)는 합성 조건·메모리 저장을 사용하고 실제 운영 대화 데이터를 변경하지 않는 범위를 설명한다. 과제의 전체 시연은 [배포·복구 보고서](02-deployment-and-recovery.md)의 검증 순서로 진행한다.
