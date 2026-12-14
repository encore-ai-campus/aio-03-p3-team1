# 혜택지킴이 AI 백엔드

FastAPI 기반의 1차 API 골격입니다. Supabase Auth 토큰 검증, 상담 요청과 로그의 저장·조회 경계, PostgreSQL 준비 상태 확인, 초기 마이그레이션을 제공합니다.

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

`supabase/migrations/20261211000000_initial_schema.sql`은 개발용 Supabase 프로젝트에 초기 테이블을 만드는 마이그레이션입니다. 적용 후 API가 사용하는 DB 역할에 조회·기록 권한을 부여합니다. 브라우저 역할인 `anon`, `authenticated`에서는 해당 테이블로 직접 접근하지 않습니다. 운영 환경의 키와 접속 문자열은 저장소 밖에 보관합니다.

## 폴더 구조

```text
app/
  main.py                     # FastAPI 생성, CORS, 라우터 등록
  core/                       # 환경 설정, PostgreSQL 연결, 공통 오류
  features/
    auth/                     # Supabase 회원가입, 로그인, 토큰 갱신, 로그아웃, 프로필
    collection/               # 공공 API 응답 샘플 수동 확인
    consultations/            # 상담 계약, 실행 연결점, 저장·조회
    health/                   # 배포 준비 상태
supabase/migrations/          # 공고·수집·상담 테이블 7개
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
| `POST /api/v1/consultations` | 로그인과 입력을 검증하고 상담 요청을 생성합니다. 기본 앱은 수집된 공고를 검색하는 템플릿 실행기(`NoticeSearchRunner`)로 답합니다. 정부24는 개인 조건, 기업마당은 사업자 조건일 때 검색하며 자료가 없는 출처는 `unavailable`, 최근 수집이 실패한 출처는 `previous`로 표시합니다. LangGraph 실행기를 `runner`로 넘기면 교체됩니다. |
| `GET /api/v1/consultations/{request_id}/trace` | 로그인한 사용자가 소유한 요청의 기록을 조회합니다. |
| `POST /api/v1/collections` | `X-Collection-Token` 헤더가 `COLLECTION_ADMIN_TOKEN`과 같을 때 정부24·기업마당을 출처별로 몇 페이지(기본 2페이지×50건) 읽어 `notice` 테이블에 `(source, source_id)` 기준으로 upsert하고 `collection_runs`·`collection_source_runs`·`collection_attempts`에 기록합니다. 토큰이 설정되지 않으면 `503 COLLECTION_DISABLED`입니다. |
| `GET /api/v1/notices` | `keyword`, `target`(`일반`·`사업자`), `source`, `include_closed`, `limit`, `offset`으로 `notice` 테이블만 검색합니다. 로그인은 필요 없고 외부 API는 호출하지 않습니다. |
| `GET /health/ready` | PostgreSQL에서 상담 테이블을 읽을 수 있으면 `200 ready`를 반환합니다. |

LangGraph 실행기는 `ConsultationRunner`에 연결합니다. OpenAI 답변 생성과 스케줄 수집, 재시도 정책은 후속 구현입니다.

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

출처별로 첫 페이지만 읽고 원본 응답 JSON을 터미널에서 확인합니다. Supabase DB에는 쓰지 않습니다.

## 공고 수집과 검색

`supabase/migrations/20261214000000_api_collection_runs.sql`을 먼저 적용합니다. GitHub Actions가 아닌 API에서 시작한 수집도 `collection_runs`에 기록할 수 있게 합니다.

```powershell
# .env에 COLLECTION_ADMIN_TOKEN=<임의의 긴 문자열> 추가 후
$headers = @{ 'X-Collection-Token' = $env:COLLECTION_ADMIN_TOKEN }
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/v1/collections -Headers $headers
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/notices?keyword=청년&target=일반'
```

- 본문은 생략할 수 있습니다. `{"sources":["gov24"],"pages":2,"per_page":50}`처럼 출처와 양을 고를 수 있고, GitHub Actions에서 호출할 때는 `github_run_id`, `github_run_attempt`를 함께 보냅니다.
- 공고는 Supabase의 `notice` 테이블 하나에 모입니다. 2026-12-13에 일괄 적재한 데이터(약 1.2만 건)가 이미 들어 있고, 수집 API는 같은 `(source, source_id)` 행을 갱신하거나 새로 추가합니다. API가 주지 않는 값(`region`, `conditions`, 정부24 상세 URL)은 기존 값을 유지합니다.
- 출처별 upsert와 실행 성공 기록은 한 트랜잭션으로 처리합니다. 한 출처의 수집이 실패해도 기존 행이 그대로 남아 검색됩니다. 검색 응답의 `sources`에서 출처별 건수, 마지막 적재 시각(`data_as_of`), 최근 수집 실패 여부를 볼 수 있습니다.
- 상담 응답의 `freshness`는 최근 API 수집이 성공한 출처만 `latest_verified`이고, 일괄 적재분만 있거나 최근 수집이 실패하면 `previous`입니다. 이를 위해 마이그레이션에서 `consultation_sources`의 버전 제약을 완화했습니다.
- 실패는 `error_code`로 남습니다: `SOURCE_KEY_MISSING`, `SOURCE_TIMEOUT`, `SOURCE_CONNECTION_FAILED`, `SOURCE_API_ERROR`(기관 오류코드·HTTP 오류), `RESPONSE_FORMAT_CHANGED`, `NO_VALID_NOTICES`(ID·제목이 있는 항목 없음), `NOTICE_WRITE_FAILED`.
- `target=일반`은 `notice.target`에 개인·가구가 들어 있는 정부24 공고, `target=사업자`는 소상공인·법인/시설/단체가 들어 있는 정부24 공고와 기업마당 공고 전체입니다. `deadline_end`가 지난 공고는 기본으로 제외하고, 날짜가 없으면(상시신청·확인필요 등) 마감되지 않은 것으로 봅니다.
- 기업마당 응답의 필드 이름(`pblancId`, `pblancNm` 등)은 실제 응답으로 아직 확인하지 않았습니다. 샘플 스크립트로 응답을 보고 다르면 `app/features/collection/mapping.py`를 맞춥니다.

## 테스트

```powershell
uv run --locked python -m unittest discover -s tests -v
```

테스트는 실제 Supabase 키 없이 모의 인증 응답과 메모리 저장소로 실행합니다.
