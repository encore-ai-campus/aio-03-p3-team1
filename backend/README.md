# 줍줍 AI 백엔드

FastAPI와 Supabase를 사용합니다. 공고 탐색·상세 조회, 사용자별 조건과 신청 준비 상태, LangGraph 상담, 운영 조회 API를 제공합니다.

## 실행

uv와 Python 3.11을 기준으로 실행합니다. 의존성은 `pyproject.toml`에 선언하고, 개발과 CI에서는 `uv.lock`의 버전으로 환경을 맞춥니다.

```powershell
uv sync --locked
if (-not (Test-Path -LiteralPath '.env')) { Copy-Item .env.example .env }
uv run --locked uvicorn app.main:app --reload
```

API 문서는 실행 후 `http://127.0.0.1:8000/docs`에서 확인합니다. 환경 설정 없이도 앱과 API 문서를 열 수 있습니다. 이 경우 준비 상태 응답은 `503 not_ready`입니다.

## Supabase 설정

| 환경변수 | 값 |
| --- | --- |
| `DATABASE_URL` | 서버 전용 PostgreSQL 접속 문자열. Supabase의 Direct 또는 Session pooler 접속 정보 사용 |
| `SUPABASE_URL` | Supabase 프로젝트 URL |
| `SUPABASE_PUBLISHABLE_KEY` | Supabase Auth 확인에 사용할 publishable 키. 클라이언트 액세스 토큰은 API 요청으로 전달 |
| `CORS_ORIGINS` | 허용할 프런트엔드 주소의 JSON 배열 |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | 담당 에이전트의 검색어 제안과 상담 답변 요약에 사용할 선택 설정 |
| `ADMIN_USER_IDS` | 운영 API를 허용할 Supabase 사용자 UUID의 JSON 배열. 기본값은 빈 배열 |

`supabase/migrations/`의 파일을 순서대로 적용합니다. API 서버는 해당 테이블의 소유자 또는 필요한 테이블 권한과 RLS 우회 권한이 있는 서버 전용 DB 역할로 접속합니다. 공고를 별도로 적재하는 팀은 이 역할에 `public.notice` 읽기 권한을 부여합니다. DB 접속 문자열과 키는 저장소 밖에 보관합니다.

## 배포 (AWS EC2)

서비스 주소는 https://jupjup-ai.duckdns.org 입니다. 서버 한 대에서 `deploy/compose.yaml`로 화면 1개와 백엔드 2개를 실행합니다.

```text
브라우저 → caddy(HTTPS·요청 분산) ┬ 화면 → web(React, Nginx)
                                └ /api → api-1, api-2(FastAPI) → Supabase·OpenAI
```

caddy는 두 백엔드에 요청을 번갈아 보냅니다. 5초마다 상태를 확인해 응답하지 않는 쪽은 빼고, 회복되면 다시 넣습니다. 응답의 `X-Served-By` 헤더로 어느 백엔드가 처리했는지 볼 수 있습니다. 두 백엔드가 같은 서버에 있으므로 서버 자체가 꺼지면 함께 멈춥니다.

| 파일 | 역할 |
| --- | --- |
| `Dockerfile` | 백엔드 이미지. 화면 이미지는 프런트 저장소의 `Dockerfile`로 만듭니다. |
| `deploy/compose.yaml`, `deploy/Caddyfile` | 컨테이너 구성, HTTPS와 요청 분산 |
| `deploy/release.py` | 서버에서 새 버전을 배포하고 확인하며, 실패하면 되돌립니다. |
| `deploy/watchdog.py` | 서버에서 계속 점검하고 자동으로 복구합니다. |
| `deploy/common.py` | 두 프로그램이 함께 쓰는 정상 판단 기준 |
| `deploy/aws/` | 로그·바깥 점검·경보·대시보드를 만드는 설정(`setup.sh`)과 배포 명령 문서 |
| `.github/workflows/deploy.yml` | 시험과 자동 배포. 프런트 저장소에도 같은 파일이 있습니다. |

### 자동 배포

팀 저장소 `main`에 병합되면 GitHub Actions가 시험 → 이미지 만들기 → 서버 배포 → 바깥에서 확인을 차례로 실행합니다. 백엔드와 화면은 따로 배포되며, 문서(`.md`)만 바뀌면 배포하지 않습니다.

1. 새 버전을 옆에서 먼저 켜서 DB 연결과 공고 조회를 확인합니다. 실패하면 교체하지 않습니다.
2. 백엔드는 한 개씩 교체하고, 앞의 것이 정상일 때만 다음을 바꿉니다. 화면은 1개라 교체할 때 잠깐 끊길 수 있습니다.
3. 실제 HTTPS 주소에서 홈 화면, 공고 조회, 실행 버전이 맞는지 확인합니다. 실패하면 이전 버전으로 되돌리고 다시 확인합니다.

| 결과 | 뜻 | 종료 코드 |
| --- | --- | --- |
| `release_verified` | 배포하고 확인까지 성공 | 0 |
| `release_stopped` | 교체 전에 중단. 기존 버전 그대로 | 2 |
| `release_rolled_back` | 배포는 실패, 이전 버전 정상 동작 확인 | 3 |
| `release_rollback_failed` | 되돌리기도 실패. 사람이 확인해야 함 | 4 |

- 버전 기록은 정상 동작을 확인한 뒤에만 바꿉니다. 되돌리기에 실패하면 기존 기록을 그대로 둡니다.
- Actions 실행 화면의 요약에 커밋, 이미지, SSM 명령 번호, 배포 결과가 남습니다.
- GitHub에는 AWS 키를 저장하지 않습니다. 팀 저장소의 `main`에서 실행할 때만 IAM 역할 `jupjup-github-api`, `jupjup-github-web`을 잠시 빌려 씁니다.
- DB 변경(`supabase/migrations/`)은 자동으로 적용되지 않습니다. 필요한 변경은 병합하기 전에 적용하세요.
- `deploy/` 파일은 자동으로 배포되지 않습니다. 고치면 서버의 `/opt/jupjup/`에도 복사해야 합니다.

### 자동 복구

`watchdog.py`가 15초마다 api-1, api-2, web, caddy를 점검하고, 세 번 연속 응답이 없으면 조치합니다.

| 상황 | 조치 |
| --- | --- |
| 응답 없음 | 재시작 → 컨테이너 새로 만들기. 최근 15분 안에 되풀이되면 다음 단계로 넘어갑니다. |
| 위 조치로 안 되고, 화면이나 두 백엔드 모두 응답 없음 | 이전 버전으로 되돌리고 실제 주소에서 확인합니다. |
| 백엔드는 응답하지만 DB를 쓸 수 없음 | 재시작으로 고칠 수 없으므로 기록하고 회복을 기다립니다. |
| 모든 단계 실패 | 30분 동안 자동 조치를 멈추고 사람에게 알립니다. |

`process_recovered`는 프로그램만 다시 켜진 것이고, `recovered`는 DB까지 정상인 것입니다. 복구 성공은 `recovered`만 셉니다.

### 운영 확인

- CloudWatch 대시보드 `jupjup`: 경보, 바깥 점검, 배포·복구 기록, 서버 CPU, 컨테이너 오류
- 로그 그룹(7일 보관): `/jupjup/operations`(배포·복구), `/jupjup/containers`(컨테이너), `/aws/lambda/jupjup-observer`(바깥 점검)
- Lambda `jupjup-observer`가 서버 밖에서 1분마다 점검하고, 3분 연속 비정상이면 경보 `jupjup-unhealthy`가 울립니다.
- 배포·복구 결과와 경보는 SNS 주제 `jupjup-alerts`로 보냅니다. 구독한 이메일에서 확인 링크를 눌러야 받을 수 있습니다.

서버 명령은 AWS Systems Manager의 Session Manager로 EC2 `jupjup-server`에 접속해 실행합니다.

```sh
sudo python3 /opt/jupjup/release.py api sha-0123456789ab   # 지정한 버전으로 배포(화면은 web)
sudo cat /opt/jupjup/state/events.jsonl                    # 배포·복구 기록
sudo systemctl stop jupjup-watchdog                        # 점검 작업 전에 자동 복구 멈추기
sudo systemctl start jupjup-watchdog                       # 다시 켜기
sudo docker kill -s STOP jupjup-api-1-1                    # 시연: 백엔드 하나를 응답 없는 상태로 만들기
```

비밀값은 Parameter Store의 `/jupjup/api-env`에 `.env` 형식으로 보관합니다. 값을 바꾼 뒤 백엔드를 다시 배포해야 반영됩니다. 도메인을 바꾸려면 서버의 `/opt/jupjup/.env.deploy`의 `SITE_DOMAIN`, `deploy/aws/setup.sh`, 두 저장소의 `deploy.yml`을 함께 고칩니다.

## 폴더 구조

```text
app/
  main.py                     # FastAPI 생성, CORS, 라우터 등록
  core/                       # 환경 설정, PostgreSQL 연결, 공통 오류
  features/
    admin/                    # 관리자용 요약·실행 이력·상태
    auth/                     # Supabase 회원가입, 로그인, 토큰 갱신, 로그아웃, 프로필
    benefits/                 # 공고 목록·상세와 조건 대조
    collection/               # 공공 API 응답 샘플 수동 확인
    consultations/            # LangGraph 상담 실행과 기록
    health/                   # 배포 준비 상태
    user_state/               # 내 조건, 저장, 신청 일정, 서류 체크
supabase/migrations/          # 공고·수집·상담·사용자 상태
tests/                        # API 계약과 접근 권한 시험
```

## API와 구현 상태

| 경로 | 현재 동작 |
| --- | --- |
| `POST /api/v1/auth/login` | `{"email":"team@example.com","password":"..."}`을 받아 Supabase Auth에서 이메일·비밀번호를 검증하고 토큰과 사용자 정보를 반환합니다. |
| `GET /api/v1/profile` | `Authorization: Bearer <access_token>`으로 현재 로그인한 사용자의 `id`, `email`, `display_name`을 조회합니다. |
| `POST /api/v1/auth/signup` | `email`, 8자 이상 `password`, 선택값 `display_name`으로 가입을 요청합니다. |
| `POST /api/v1/auth/refresh` | JSON의 `refresh_token`으로 액세스 토큰과 리프레시 토큰을 다시 발급합니다. |
| `POST /api/v1/auth/logout` | `Authorization: Bearer <access_token>`으로 현재 세션의 리프레시 토큰을 폐기하고 `204`를 반환합니다. |
| `GET /api/v1/benefits` | `kind=personal\|business`, `q`, `category`, `sort=deadline\|name\|match`, `verdict`, `page`, `page_size`로 공고를 탐색합니다. 로그인 토큰이 있으면 저장한 조건을 적용합니다. |
| `GET /api/v1/benefits/{benefit_id}` | 공고 상세, 원문 링크, 공고 기준일, 확인 가능한 준비 서류를 조회합니다. |
| `GET /api/v1/me/conditions`, `PATCH /api/v1/me/conditions` | 내 개인·사업장 조건을 조회하거나 수정합니다. 요청에서 생략한 필드는 유지되고 `null`을 보내면 해당 값이 지워집니다. |
| `GET /api/v1/me/benefits` | 내 혜택 상태를 조회합니다. 선택 쿼리 `saved`, `planned`로 필터링할 수 있습니다. |
| `PATCH /api/v1/me/benefits/{benefit_id}` | `saved`, `planned`, `document_checks` 중 보낸 값만 변경합니다. 예시 `{"planned":true,"document_checks":{"document-id":true}}`. |
| `POST /api/v1/consultations/conditions/extract` | 로그인 후 `question`과 선택값 `confirmed_conditions`를 보내면 사용자가 확인할 조건 초안과 누락 항목을 반환합니다. |
| `POST /api/v1/consultations/turns` | 로그인 후 채팅 한 턴을 처리합니다. 첫 요청은 `{"message":"우리 동네 구직 지원 찾아줘"}`, 다음 요청은 `{"message":"관악구요","previous_turn_id":"직전 응답의 turn_id"}`입니다. |
| `POST /api/v1/consultations` | `question`과 사용자가 확인한 `confirmed_conditions`로 LangGraph를 실행합니다. 공고 후보, 판단 근거, 답변과 출처 상태를 반환하고 실행 기록을 저장합니다. |
| `GET /api/v1/consultations/{request_id}/trace` | 로그인한 사용자가 소유한 요청의 기록을 조회합니다. |
| `GET /api/v1/admin/overview`, `GET /api/v1/admin/runs`, `GET /api/v1/admin/runs/{run_id}`, `GET /api/v1/admin/system` | 허용된 관리자가 실행 건수, 수집·상담 이력, 서버 및 기록된 출처 상태를 읽습니다. |
| `POST /api/v1/collections` | `X-Collection-Token` 헤더가 `COLLECTION_ADMIN_TOKEN`과 같을 때 정부24·기업마당을 출처별로 몇 페이지(기본 2페이지×50건) 읽어 `notice` 테이블에 `(source, source_id)` 기준으로 upsert하고 `collection_runs`·`collection_source_runs`·`collection_attempts`에 기록합니다. 토큰이 설정되지 않으면 `503 COLLECTION_DISABLED`입니다. |
| `GET /api/v1/notices` | `keyword`, `target`(`일반`·`사업자`), `source`, `include_closed`, `limit`, `offset`으로 `notice` 테이블만 검색합니다. 로그인은 필요 없고 외부 API는 호출하지 않습니다. |
| `GET /api/version` | 실행 중인 배포 버전을 `{"app_version":"..."}`으로 반환합니다. DB를 쓰지 않습니다. |
| `GET /health/ready` | 현재 버전이 사용하는 공고·상담·사용자 상태 테이블과 필드를 읽을 수 있으면 `200 ready`를 반환합니다. |

### 상담 에이전트 협업

지역은 LLM이 거주지·본인 사업장의 원문 표현을 추출한 뒤, 로컬 법정동 후보 데이터로 검증합니다. 학교·직장·방문지는 거주지로 취급하지 않습니다. 여러 후보가 나오거나 자료에 없는 지명은 사용자에게 확인하며, 원문에 없는 상위 지역을 모델이 만들어 낸 경우 사용하지 않습니다. 후보 목록과 출처를 가진 통칭 데이터의 갱신 방법은 `app/core/data/README.md`에 있습니다. 지역 확인 답변에도 설정된 OpenAI 모델을 사용하며 호출 실패 시 지역을 추정하지 않고 재확인합니다.

자기소개만 입력하면 저장된 조건을 유지하고 원하는 분야를 먼저 묻습니다. 분야를 선택한 뒤에는 검색된 공고에서 확인된 요건 중 누락된 항목을 최대 두 번 추가로 묻습니다. 현재 추가 확인은 재학 상태, 건설근로자 본인·자녀 해당 여부, 기준 중위소득 구간, 가구·주거 상태를 지원합니다. 모르는 항목은 건너뛸 수 있습니다. 응답의 `recommended_count`는 확인된 기본 조건 일치 건수, `review_count`는 추가 확인 후보 건수이며 최종 수급 자격을 뜻하지 않습니다. 원문에서 판독하지 못한 조건은 별도 확인이 필요합니다.

채팅 검색 응답은 `total_count`에 전체 검색 건수를 담고, `result.candidates`에는 최대 6건을 담습니다. `result_scope`, `search_topic`, `turn_id`로 탐색 화면을 열 수 있습니다. 로그인 후 `GET /api/v1/consultations/turns/{turn_id}/benefits?kind=personal&page=1&page_size=20`을 호출하면 해당 사용자의 상담에 저장된 조건과 검색 주제로 전체 공고를 조회합니다. `kind`는 상담 범위 안에서 선택하며 `q`, `category`, `sort`, `verdict`로 탐색 조건을 조정할 수 있습니다. 목록은 조회 시점의 자료를 사용하므로 데이터가 갱신되면 건수가 바뀔 수 있습니다.

채팅에서는 매 메시지마다 `/turns`를 호출합니다. 첫 메시지에 저장된 프로필을 적용하려면 `confirmed_conditions`를 함께 보냅니다. 화면에는 응답의 `message`를 추가하고, `kind=results`일 때만 `result.candidates` 순서대로 카드를 붙입니다. `clarification`은 보충 질문, `follow_up`은 앞서 보여준 공고에 대한 답변입니다. 각 응답의 `turn_id`를 다음 메시지에 전달하고, 새 상담은 이전 ID를 생략합니다. 검색 실행 기록은 `result.request_id`로 조회합니다.

대화 그래프는 지역 맞춤 검색에 필요한 지역이 없으면 지역만 묻습니다. 일반 검색은 바로 실행하며 소득·주거 상태는 선택 사항입니다. “첫 번째 공고 마감일은?”, “그중 소득을 보는 건?” 같은 질문에는 마지막 검색 시점의 후보와 원문 링크를 사용합니다. 후보가 여러 개인데 대상을 특정할 수 없으면 번호나 제목을 묻습니다. 서버는 사용자별로 검색 조건과 표시한 후보 순서를 `consultation_chat_turns`에 저장합니다.

| 역할 | 받는 정보와 맡은 일 |
| --- | --- |
| 슈퍼바이저 `PLAN` | LLM이 질문·확인된 조건을 보고 출처별 검색어와 작업 목적을 작성합니다. 확인된 개인·사업자 범위 안에서 검색 담당에게 배정합니다. |
| 개인 혜택 에이전트 `PERSONAL` | 전달받은 목적·개인 조건·검증 피드백으로 LLM이 검색 전략을 정하고 정부24 DB 조회 도구를 실행합니다. |
| 사업자 지원 에이전트 `BUSINESS` | 전달받은 목적·사업장 조건·검증 피드백으로 별도 LLM 역할이 검색 전략을 정하고 기업마당 DB 조회 도구를 실행합니다. |
| 검증 에이전트 `VERIFY` | 독립 LLM 호출로 원래 목적·실제 검색어·공고 근거를 비교하여 수용, 출처별 재검색 요청, 사용자 조건 추가 확인 중 하나를 선택합니다. |
| 답변 `RESPONSE` | 검증 결과와 출처 상태를 유지하면서 최종 답변을 요약합니다. 검증 한도 초과·검증 모델 실패는 부분 완료로 안내합니다. |

```mermaid
flowchart LR
  PLAN --> PERSONAL
  PLAN --> BUSINESS
  PERSONAL --> VERIFY
  BUSINESS --> VERIFY
  VERIFY -->|근거 부족·검색 부적합| PERSONAL
  VERIFY -->|근거 부족·검색 부적합| BUSINESS
  VERIFY -->|수용·조건 추가 확인·한도 종료| RESPONSE
```

각 역할은 별도 지시문과 구조화된 입출력으로 모델을 호출합니다. 기본 모델은 OPENAI_MODEL이며, 판단용 OPENAI_PLANNING_MODEL과 답변용 OPENAI_ANSWER_MODEL을 별도로 지정할 수 있습니다. 두 출처를 모두 조회할 때는 개인 담당 다음에 사업자 담당을 실행합니다. 재검색 시 해당 출처의 이전 결과를 교체하고 다른 출처의 결과를 유지합니다. 탐색 화면도 최종 담당자가 실행한 검색어를 사용합니다.

검증 담당의 의미 재검색은 출처별 최대 한 번 허용하며, 워크플로 시작 후 60초가 지나면 추가 재검색을 배정하지 않습니다. 검색 담당은 DB 연결 오류에 별도로 한 번 재시도합니다. 사용자 소득·재학 등 미확인 사실은 추가 질문으로 처리합니다. 검증 판단으로 자격 대조 결과를 변경하지 않습니다.

재검색 사유는 목적과 무관한 결과(`off_topic`), 실제 0건(`empty_results`), 사용자가 명시한 하위 분야 누락(`missing_aspect`)으로 구분합니다. 상위 6건만 표시됐다는 이유나 미확인 자격만으로 재검색하지 않도록 검증 담당에게 전체 건수와 판단 기준을 전달합니다. 실제 결과가 있는데 0건이라고 요청하면 서버가 재검색을 차단합니다. 공고 대조에서 확인된 누락 조건을 검증 담당도 지목하면 재검색 대신 조건 확인으로 처리합니다. 추가 질문이 예정된 상태의 하위 분야 보완도 조건 확인을 우선합니다.

검색 담당이 재검색 피드백을 받은 뒤에도 같은 검색어를 제안하면 해당 요청 안에서 이전 결과를 재사용하여 DB·임베딩 조회를 생략합니다. 검색어·후보·출처 상태가 모두 그대로면 중복 검증 모델 호출도 생략하고 `RESEARCH_NO_PROGRESS` 부분 완료로 기록합니다. 검색어가 바뀐 경우에는 DB 조회와 독립 검증을 다시 실행하며, 다른 출처의 결과는 유지합니다.

채팅의 조건 추가 질문 여부는 최종 답변 생성 전에 판단합니다. 추가 질문이 있으면 답변 모델을 호출하지 않고 `RESPONSE.summary.answer_skipped=true`를 기록합니다. 사용자가 조건을 답하거나 건너뛰어 결과를 보여주는 턴에서는 답변을 생성합니다. 검증 담당의 판단과 DB 자격 대조는 추가 질문 턴에도 유지합니다. `VERIFY.summary.research_skips`와 검색 담당의 `research_skipped`로 재검색을 생략한 이유를 확인할 수 있습니다. 이 변경에는 환경변수나 DB 마이그레이션 추가가 필요하지 않습니다.

같은 요청 ID의 trace에 역할별 검색어·판단 근거·피드백·재검색 횟수를 기록합니다. 반복 실행한 노드의 이전 판단은 summary.rounds에 남습니다. DB 재시도 후 최신 자료를 정상 확인한 경우의 recovered와, 의미 재검색 후 검증 담당이 수용한 research_resolved를 구분합니다. 이전 자료 사용도 별도로 표시합니다. 기존 테이블을 사용하므로 이번 에이전트 구조 변경에는 추가 마이그레이션이 필요하지 않습니다.

OPENAI_API_KEY와 OPENAI_MODEL이 설정되면 역할별 LLM 판단을 활성화합니다. 설정이 없으면 규칙 경로로 실행하며, 호출 실패는 trace에 fallback으로 기록합니다. 검증 모델 실패 시 유효하게 조회된 결과를 부분 완료로 안내합니다.

터미널에서도 역할별 판단과 재검색 요청을 확인할 수 있습니다. 아래 명령은 시험용 공고를 사용하고 DB에 기록을 저장하지 않습니다.

```powershell
uv run --locked python -X utf8 -m tests.trace_consultation --model
```

## 적재된 공고 연결

### 하이브리드 검색과 모델 사용량

상담과 상담의 ‘모두 보기’는 키워드 검색 후보와 임베딩 의미 검색 후보를 RRF(순위 역수 합산)로 합칩니다. 두 검색 모두 출처·지역·분야 필터를 적용하고, 합친 뒤 기존 자격 대조로 알려진 부적합 공고를 제외합니다. 의미가 비슷하다는 이유로 신청 자격을 확정하지 않습니다. 일반 비로그인 탐색은 키워드 검색을 사용합니다.

`supabase/migrations/20261215000002_notice_embeddings.sql`을 적용한 뒤 공고를 색인합니다. pgvector 512차원 벡터를 별도 `notice_embeddings` 테이블에 저장하며 브라우저의 직접 조회 권한은 부여하지 않습니다. 모델은 기본 `text-embedding-3-small`입니다.

```powershell
uv run --locked python -X utf8 -m app.features.benefits.index_embeddings --batch-size 32
# 소량만 먼저 처리하려면 --limit 100 추가
```

새 공고 수집 후 같은 명령을 실행하면 내용 해시가 달라진 공고만 변환합니다. 모델이 바뀌면 새 모델용 색인이 필요합니다. 동시 색인은 DB 잠금으로 중복 실행을 막고, 배치별로 저장하므로 중단 후 다시 실행할 수 있습니다. 색인 도중 원문이 바뀐 행은 저장을 건너뛰고 다음 실행에서 처리합니다. 아래 일일 갱신 작업은 수집 후 색인을 자동 실행합니다. HTTP 수집 API 자체는 색인을 실행하지 않습니다. 색인되지 않았거나 원문이 바뀐 공고는 키워드 검색에 계속 포함됩니다.

임베딩 입력은 공개 공고의 제목·요약·대상·분야이며 문서당 최대 UTF-8 6,000바이트입니다. 검색 시에는 담당 에이전트의 검색어를 변환합니다. 같은 검색어의 벡터는 서버 프로세스에서 5분간 재사용합니다. 테이블·색인이 없거나 임베딩 호출이 실패하면 키워드 검색으로 전환하고 `retrieval_mode=keyword`로 표시합니다.

| 설정 | 기본값과 용도 |
| --- | --- |
| `HYBRID_SEARCH_ENABLED` | `true`. `false`이면 키워드 검색만 실행 |
| `EMBEDDING_MODEL` | `text-embedding-3-small`. 512차원을 지원하는 모델 필요 |
| `HYBRID_MIN_SIMILARITY` | `0.30`. 의미 후보의 최소 코사인 유사도 |
| `HYBRID_CANDIDATE_LIMIT` | `60`. 출처·조건별 의미 후보 상한, 허용 범위 10~200 |
| `OPENAI_PLANNING_MODEL` | 생략하면 `OPENAI_MODEL`. 조건 해석·지역 해석·네 에이전트 판단 |
| `OPENAI_ANSWER_MODEL` | 생략하면 `OPENAI_MODEL`. 최종 답변 |

의미 후보의 상한 때문에 전체 건수는 키워드 일치 공고와 상위 의미 후보를 합친 건수입니다. 모든 관련 공고를 빠짐없이 찾았다는 뜻은 아닙니다. 유사도·후보 상한은 실제 질문별 적합도를 확인하면서 조정합니다.

슈퍼바이저·개인 검색·사업자 검색·검증의 네 역할과 검증 후 재검색 루프를 유지합니다. 동일한 모델·입력·지시문에 대한 유효한 판단만 3분간 캐시하며, 검증 입력에는 조회한 후보·조건·출처 상태를 포함합니다. 공고의 부족한 조건에 답하는 후속 턴에서는 이전 출처별 검색 계획을 재사용하고 DB 조회·자격 대조·검증을 다시 실행합니다. 최종 답변은 추가 질문이 끝나고 결과를 보여줄 때 생성합니다. 검증 담당이 재검색을 요청하면 검색 담당의 모델 판단을 다시 실행합니다.

`POST /api/v1/consultations/turns` 응답과 상담 결과의 `model_usage`에는 역할별 실제 API 호출 수, 입력·출력 토큰, 제공자 캐시 토큰, 로컬 캐시 적중, 실패 수, 소요 시간이 담깁니다. `RESPONSE` 실행 기록에도 저장하며 터미널 테스트에서도 출력합니다. 금액은 모델별 단가에 따라 달라지므로 토큰 수와 별도로 계산해야 합니다. 캐시는 프로세스별 메모리 캐시이고 서버 재시작 시 비워집니다.

벡터 검색의 실제 DB 회귀 검사는 아래 명령으로 수행합니다. 시험용 벡터 행만 트랜잭션에 넣고 종료 시 되돌리며 OpenAI API는 호출하지 않습니다.

```powershell
uv run --locked python -X utf8 -m tests.live_hybrid_check
```

조회 API와 상담은 공고를 `public.notice`에서만 읽습니다. 팀에서 적재한 데이터와 수집 API가 갱신한 데이터가 모두 이 테이블에 있습니다. 수집 기록(`collection_source_runs`)은 출처별 최신 수집 성공·실패 상태를 표시하는 데만 씁니다. 이 테이블의 계약은 `(source, source_id)` 공고 식별자, 공고명과 원문 URL, `data_as_of` 기준일입니다. 출처 값은 `gov24`와 `bizinfo`를 사용합니다.

응답의 `benefit_id`는 출처와 원본 ID로 생성됩니다. 프런트에서 저장한 혜택, 상담 후보, 상세 조회에 같은 ID를 사용합니다. 원문에만 있는 조건이나 별도 서류 목록이 확인되지 않은 항목은 공고 원문에서 확인할 수 있습니다.

## 인증 흐름

로그인 응답은 `access_token`, `refresh_token`, `token_type`, `expires_in`, `user`를 반환합니다. 프로필과 상담 요청에는 액세스 토큰을 보냅니다. 로그인에는 기존 Supabase Auth 계정을 사용하고, 프로필 이름은 Supabase 사용자 메타데이터의 `full_name` 또는 `name`을 읽습니다.

회원가입에는 Supabase의 이메일 인증 제공자와 신규 사용자 가입 허용 설정이 필요합니다. `display_name`을 입력하면 사용자 메타데이터에 저장됩니다. 가입 응답의 `status`가 `confirmation_required`이면 `session`은 `null`입니다. 이메일 인증 안내를 보여주고, 사용자가 인증을 마친 후 로그인하도록 연결합니다. 이메일 링크의 기본 이동 주소는 Supabase Auth의 Site URL입니다. 가입 시 토큰이 발급되는 설정에서는 `signed_in`과 로그인 응답과 같은 구조의 `session`을 반환합니다.

토큰 갱신이 성공하면 클라이언트에 저장한 두 토큰을 모두 응답의 값으로 교체합니다. 로그아웃 후에는 클라이언트에서도 두 토큰을 삭제합니다. 이미 발급된 액세스 토큰은 만료까지 유효할 수 있습니다.

## 공공 API 응답 샘플 확인

백엔드 `.env`에 아래 키를 추가합니다. 각 서비스에서 사용 권한을 받은 공공데이터포털 인증키를 입력합니다. 키가 같더라도 두 변수에 각각 넣어 출처별로 확인할 수 있습니다.

| 환경변수 | 출처 |
| --- | --- |
| `GOV24_SERVICE_KEY` | 행정안전부 대한민국 공공서비스(혜택) 정보 |
| `BIZINFO_SERVICE_KEY` | 중소벤처기업부 중소기업 지원사업 공고 조회 서비스 |

```powershell
uv run --locked python -X utf8 -m app.features.collection.sample_apis gov24
uv run --locked python -X utf8 -m app.features.collection.sample_apis bizinfo
uv run --locked python -X utf8 -m app.features.collection.sample_apis all --limit 2
```

이 명령은 원본 응답의 첫 페이지만 출력합니다. 혜택 조회 API는 위의 PostgreSQL 테이블을 사용합니다.

## 공고 수집과 검색

### 일일 자동 갱신 (GitHub Actions)

`.github/workflows/daily-refresh.yml`이 **매시간 17분에 완료 여부를 확인하고, 한국시간 오전 4시 17분 이후 오늘 성공 기록이 없을 때** **정부24·기업마당 전체 페이지 수집 → Supabase upsert → 새 공고·내용이 바뀐 공고만 임베딩 갱신 → 미색인 잔여 건수 확인**을 실행합니다. 정각의 예약 집중 시간을 피했으며, GitHub 예약 실행은 상황에 따라 지연될 수 있습니다. EC2 자원을 사용하지 않고 GitHub의 Ubuntu 실행 서버에서 수행합니다.

**main에 병합되어야 예약이 활성화**됩니다. 원본 저장소 `joel10195/aio-03-p3-1team-backend`의 `main`에서만 실행하며 포크·다른 브랜치에서는 운영 DB에 접근하지 않습니다. Actions → ‘일일 공고 수집과 임베딩 갱신’ → Run workflow에서 main을 선택해 수동 실행할 수 있습니다. 기본값은 오늘 이미 성공했으면 건너뛰며, 다시 수집하려면 `force`를 선택합니다. PR에서는 이 작업을 실행하지 않습니다. 기존 배포 workflow는 별도로 유지합니다.

필수 조건과 최초 설정:

1. 기존 수집 관련 마이그레이션과 `20261215000002_notice_embeddings.sql`이 Supabase에 적용되어 있어야 합니다. 실행 전에 임베딩 테이블을 조회하며 누락 시 수집·OpenAI 호출을 시작하지 않습니다.
2. 원본 백엔드 저장소 Settings → Secrets and variables → Actions → Repository secrets에 `DATABASE_URL`, `GOV24_SERVICE_KEY`, `BIZINFO_SERVICE_KEY`, `OPENAI_API_KEY`를 등록합니다. **로컬 `.env`에만 넣으면 GitHub Actions에 전달되지 않습니다.** `.env`는 커밋하지 않습니다. 외부 API 키는 각각 해당 API의 조회 권한이 필요합니다.
3. 선택 사항으로 Repository variables에 `EMBEDDING_MODEL`을 등록합니다. 기본값은 `text-embedding-3-small`이며 기존 벡터를 생성한 모델과 일치해야 합니다.
4. `DATABASE_URL`은 GitHub 실행 서버에서 접근 가능하고 PostgreSQL 세션 advisory lock을 지원해야 합니다. Supabase 세션 풀러(보통 포트 5432)를 사용하고 트랜잭션 풀러(보통 6543)는 사용하지 않습니다. 네트워크 제한을 설정한 경우 GitHub 실행 서버의 접근도 허용해야 합니다.

수집 단계는 GitHub Secrets를 환경변수로 받아 Supabase·외부 API·OpenAI에 직접 연결합니다. Parameter Store나 EC2에 접근하지 않으며 수집을 위한 AWS 권한 설정도 필요 없습니다. Secret은 실제 수집 단계에만 주입하고 `.env` 파일이나 `$GITHUB_ENV`에 쓰지 않습니다. GitHub Secrets의 로그 마스킹을 사용하며 검증 예외는 메시지 원문 대신 종류만 기록합니다. 키·DB 접속값이나 사용자 정보는 보고서에 포함하지 않습니다.

작업의 `concurrency`와 DB 잠금으로 중복 실행을 막고 기존 색인 잠금도 유지합니다. API를 통한 별도 수동 수집은 일일 잠금에 참여하지 않으므로 같은 시간에 실행하지 마세요. 실제 수집 실행은 최대 90분이며, 전체 성공만 종료 코드 0, 부분 성공·실패는 1, 이미 작업 실행 중이면 3입니다. 실패·부분 완료 시 다음 시간의 확인에서 다시 시도합니다. 매번 실제 재시도를 하는 것은 아니며 오늘 성공한 경우에는 외부 API·임베딩 호출을 생략합니다.

예약 누락 보완: `ci/daily_refresh_gate.py`가 한국시간 날짜와 실제 `refresh` job의 성공 여부를 GitHub API로 확인합니다. 알림만 실패한 실행은 수집 성공으로 인정하고, 확인 job만 성공하거나 수집이 부분 완료된 실행은 인정하지 않습니다. 완료 여부를 조회할 수 없으면 임의로 재수집하지 않고 확인 job을 실패 처리해 알립니다. 자동 시간 확인은 가벼운 Ubuntu job이며 실제 수집의 API·OpenAI 키를 받지 않습니다. 확인 자체도 Actions 실행 시간을 사용합니다.

한 번의 예약 이벤트가 누락되면 다음 시간의 이벤트가 보완합니다. GitHub 예약 시스템 전체가 멈추거나 모든 이벤트가 누락되는 경우까지 실행 시각·일일 성공을 보장하는 구조는 아닙니다. 실행 기록에 `event=schedule`이 생성되는지와 gate의 `reason`을 확인하세요. 정상적인 미실행은 `before_daily_start` 또는 `already_refreshed_today`이며 이때 알림 job도 건너뛰어 중복 알림을 막습니다. GitHub에서 관리하는 예약 자체의 미생성 사유는 저장소 실행 로그에 남지 않을 수 있습니다.

출처당 최대 500페이지×100건을 확인합니다. 끝을 확인하기 전에 한도에 닿으면 `PAGE_LIMIT_REACHED`로 실패 처리하고 그 출처의 불완전한 결과는 저장하지 않습니다. 기존 HTTP 수집 API의 최대 5페이지 제한은 유지합니다. 외부 API에서 사라진 공고를 DB에서 자동 삭제하지 않습니다. 한 출처가 실패해도 성공한 출처는 저장·색인하며 전체 상태는 `partial`로 남깁니다. 두 출처가 모두 실패하면 색인을 생략하고 기존 공고를 유지합니다.

임베딩은 기본 최대 20,000건·배치 16건이며 변경 없는 해시는 재호출하지 않습니다. 한도 초과·동시 원문 변경으로 미색인이 남으면 `remaining`과 `partial`을 기록합니다. 임베딩 실패 시 수집 성공 데이터와 완료된 색인 배치는 유지되므로 원인을 해결한 뒤 수동 재실행하면 됩니다.

결과는 Actions 로그·Step summary에 출처별 오류·건수, 수집 run_id, 색인·미색인 건수와 모델 사용량으로 남습니다. 수집은 `collection_runs`·`collection_source_runs`·`collection_attempts`에도 기록하고 GitHub run ID·attempt로 연결합니다(`trigger=github_actions`). 같은 실행·attempt를 중복 기록하지 않습니다. 성공·실패·시간 초과 결과와 실행 링크는 별도 notify job에서 기존 SNS `jupjup-alerts`로 보냅니다. SNS 이메일 구독 확인과 관련 AWS 권한은 기존 배포 때와 동일하게 필요합니다.

이전에 EC2 타이머를 수동 설치한 경우 다음 명령으로 중지해 예약을 하나만 유지합니다. 이번 구현의 EC2 타이머 파일은 제거했으므로 새로 설치할 것은 없습니다.

```sh
sudo systemctl disable --now jupjup-refresh.timer
```

개발 환경에서 `.env`를 이용해 동일 로직을 시험하는 명령은 다음과 같습니다. 실제 외부 API·DB와 유료 임베딩을 사용합니다.

```sh
uv run --locked python -X utf8 -m app.features.collection.refresh --max-pages 500 --index-limit 20000 --batch-size 16
```

### 수동 수집 API

`supabase/migrations/20261214000004_api_collection_runs.sql`을 먼저 적용합니다. GitHub Actions가 아닌 API에서 시작한 수집도 `collection_runs`에 기록할 수 있게 합니다.

```powershell
# .env에 COLLECTION_ADMIN_TOKEN=<임의의 긴 문자열> 추가 후
$headers = @{ 'X-Collection-Token' = $env:COLLECTION_ADMIN_TOKEN }
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/v1/collections -Headers $headers
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/notices?keyword=청년&target=일반'
```

- 본문은 생략할 수 있습니다. `{"sources":["gov24"],"pages":2,"per_page":50}`처럼 출처와 양을 고를 수 있고, GitHub Actions에서 호출할 때는 `github_run_id`, `github_run_attempt`를 함께 보냅니다.
- 공고는 Supabase의 `notice` 테이블 하나에 모입니다. 2026-12-13에 일괄 적재한 데이터(약 1.2만 건)가 이미 들어 있고, 수집 API는 같은 `(source, source_id)` 행을 갱신하거나 새로 추가합니다. API가 주지 않는 값(`region`, `conditions`, 정부24 상세 URL)은 기존 값을 유지합니다.
- 출처별 upsert와 실행 성공 기록은 한 트랜잭션으로 처리합니다. 한 출처의 수집이 실패해도 기존 행이 그대로 남아 검색됩니다. 검색 응답의 `sources`에서 출처별 건수, 마지막 적재 시각(`data_as_of`), 최근 수집 실패 여부를 볼 수 있습니다.
- 실패는 `error_code`로 남습니다: `SOURCE_KEY_MISSING`, `SOURCE_TIMEOUT`, `SOURCE_CONNECTION_FAILED`, `SOURCE_API_ERROR`(기관 오류코드·HTTP 오류), `RESPONSE_FORMAT_CHANGED`, `NO_VALID_NOTICES`(ID·제목이 있는 항목 없음), `NOTICE_WRITE_FAILED`.
- `target=일반`은 `notice.target`에 개인·가구가 들어 있는 정부24 공고, `target=사업자`는 소상공인·법인/시설/단체가 들어 있는 정부24 공고와 기업마당 공고 전체입니다. `deadline_end`가 지난 공고는 기본으로 제외하고, 날짜가 없으면(상시신청·확인필요 등) 마감되지 않은 것으로 봅니다.
- 기업마당 응답의 필드 이름(`pblancId`, `pblancNm` 등)은 실제 응답으로 아직 확인하지 않았습니다. 샘플 스크립트로 응답을 보고 다르면 `app/features/collection/mapping.py`를 맞춥니다.

## 테스트

```powershell
uv run --locked python -m unittest discover -s tests -v
```

테스트는 실제 Supabase 및 OpenAI 키 없이 실행합니다.

상담 그래프의 실행 순서와 단계별 상태, 소요 시간은 터미널에서 확인할 수 있습니다.

```powershell
uv run --locked python -X utf8 -m tests.trace_consultation --interactive
uv run --locked python -X utf8 -m tests.trace_consultation
uv run --locked python -X utf8 -m tests.trace_consultation "구직 혜택이 있나요?"
uv run --locked python -X utf8 -m tests.trace_consultation --simulate recover
uv run --locked python -X utf8 -m tests.trace_consultation --simulate fail
```

대화형 메뉴에서 질문, 공고 데이터, 장애, 답변 방식을 고르고 조건 초안을 확인합니다. 실행 중에는 단계별 기록이 출력되고, 마지막에는 상담 답변과 공고 후보를 볼 수 있습니다. OpenAI를 선택했고 `OPENAI_MODEL`이 비어 있으면 이번 실행에만 사용할 모델을 입력할 수 있습니다.

기본 질문은 개인 혜택과 사업자 지원을 모두 조회하는 흐름을 실행합니다. `--simulate recover`는 정부24 조회의 첫 시도만 실패시키고, `--simulate fail`은 정부24의 두 시도를 모두 실패시킵니다. `--database`는 `DATABASE_URL`의 실제 공고를 읽고, `--model`은 설정된 OpenAI 모델을 사용합니다. 터미널 시험은 상담 기록을 저장하지 않습니다.
