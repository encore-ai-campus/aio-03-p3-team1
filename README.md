<p align="center">
  <img src="docs/assets/readme-banner.svg" alt="줍줍 AI — 대화로 찾는 나에게 맞는 지원 혜택" width="100%" />
</p>

<p align="center">
  <a href="https://jupjup-ai.duckdns.org">서비스 바로가기</a> ·
  <a href="docs/README.md">제출 보고서</a> ·
  <a href="docs/evidence/README.md">검증 기록</a> ·
  <a href="#로컬-실행">로컬 실행</a>
</p>

# 줍줍 AI

“어떤 혜택을 받을 수 있을까?”라는 질문에서 시작해, 필요한 조건을 대화로 확인하고 관련 공고를 찾아주는 서비스입니다. 정부24·기업마당 공고를 검색하고, 추천 이유와 추가 확인 사항을 함께 안내합니다.

이 저장소는 ‘멀티 에이전트 협업 및 서비스 운영’ 과제의 제출본입니다. 프론트엔드·백엔드 코드, 원본 커밋 이력, 설계·운영 보고서와 테스트 기록을 모았습니다.

| 서비스 | 에이전트 협업 | 서비스 운영 |
| --- | --- | --- |
| 조건에 맞는 공고 탐색·상담 | 계획 → 출처별 검색 → 검증 → 제한된 재검색 | 상태 확인 → 장애 감지 → 자동 복구 → 재검증·알림 |

## 서비스 사용 흐름

```text
“29살 관악구 구직자예요.”
        ↓
원하는 지원 분야와 필요한 조건 확인
        ↓
추천 이유와 함께 공고 6개, 전체 검색 건수 안내
        ↓
이전 공고에 후속 질문 / 같은 조건으로 모두 보기
```

| 기능 | 동작 |
| --- | --- |
| 대화형 조건 확인 | 자기소개만 입력하면 원하는 분야부터 묻고, 공고에 필요한 조건을 추가로 확인합니다. |
| 모호한 지역 재확인 | 송도·중구처럼 여러 지역을 뜻할 수 있는 지명은 후보를 확인한 뒤 되묻습니다. |
| 조건별 추천 | 확인된 조건에 맞는 공고와 추가 확인이 필요한 공고를 구분합니다. |
| 후속 질문·전체 탐색 | “첫 번째 공고 신청 방법은?” 같은 질문을 이어가고 상담 조건으로 전체 결과를 탐색합니다. |
| 하이브리드 검색 | 키워드 검색과 임베딩 벡터 검색을 함께 사용합니다. |
| 내 혜택 관리 | 사용자 조건, 관심 혜택, 신청 준비·서류 체크 상태를 저장합니다. |

최종 신청 자격은 각 기관의 공고 원문에서 확인해야 합니다.

## 실제 사용 화면과 입력 예시

배포된 서비스에서 시연 계정으로 실행한 화면입니다. 아래 건수는 2026-12-17 촬영 당시의 결과이며, 저장된 조건·공고 갱신·검색 판단에 따라 달라질 수 있습니다.

<details>
<summary>서비스 홈 화면</summary>

![줍줍 AI 실제 서비스 홈 화면](docs/assets/screenshots/home.png)

</details>

### 공고 추천

입력 예시:

> 29살 서울 관악구 구직자예요. 취업 훈련 지원을 찾고 있어요.

이 실행에서는 전체 52건을 찾고, 기본 조건이 맞는 추천 10건과 추가 확인 후보 42건을 구분했습니다. 상담에는 6개 공고를 먼저 보여줍니다.

<p align="center">
  <img src="docs/assets/screenshots/consultation-results.png" alt="실제 상담 결과: 추천 10건과 추가 확인 후보 42건 중 6개 먼저 표시" width="680" />
</p>

<details>
<summary>전체 건수와 모두 보기 버튼</summary>

![추천·추가 확인 후보·전체 52건 모두 보기 버튼](docs/assets/screenshots/consultation-show-all.png)

</details>

### 이전 공고에 이어서 질문

입력 예시:

> 첫 번째 공고는 어떻게 신청하나요?

앞서 추천한 공고를 기억해 신청 방법과 공고 원문 링크를 안내합니다.

<details>
<summary>실제 후속 질문·답변 화면</summary>

![첫 번째 공고의 신청 방법을 묻고 원문 링크를 안내받은 화면](docs/assets/screenshots/consultation-followup.png)

</details>

### 같은 조건으로 전체 공고 탐색

‘검색 후보 52건 모두 보기’를 누르면 상담에서 확인한 조건을 그대로 적용해 탐색 화면으로 이동합니다. 촬영 당시 전체 52건 중 첫 페이지에 20개 공고를 불러왔습니다.

![상담 조건과 전체 52건을 유지한 실제 혜택 탐색 화면](docs/assets/screenshots/benefits-explore.png)

화면 촬영 방법과 실행 내용은 [사용 화면 안내](docs/assets/screenshots/README.md)에 정리했습니다. 로그인 정보는 공개 자료에 포함하지 않았습니다.

## 멀티 에이전트 구조

```mermaid
flowchart LR
    USER[질문·확인된 조건] --> PLAN[계획 에이전트]
    PLAN --> SEARCH[개인·사업자 검색 에이전트]
    SEARCH --> VERIFY[검증 에이전트]
    VERIFY -->|보완 필요·한도 내| SEARCH
    VERIFY -->|수용·추가 질문·한도 종료| ANSWER[결과 안내]
```

| 역할 | 담당 작업 |
| --- | --- |
| 계획 `PLAN` | 질문과 조건을 해석해 정부24·기업마당 검색 작업을 배정합니다. |
| 개인 혜택 `PERSONAL` | 개인 조건에 맞는 정부24 공고를 검색합니다. |
| 사업자 지원 `BUSINESS` | 사업장 조건에 맞는 기업마당 공고를 검색합니다. |
| 검증 `VERIFY` | 검색 결과를 검토해 수용·재검색·추가 질문을 결정합니다. |

네 역할이 각각 LLM으로 판단하고 같은 요청의 조건·검색 결과·검증 의견을 전달합니다. 개인·사업자 혼합 요청은 두 검색을 순서대로 실행합니다. 답변 생성은 별도 단계이며 필요한 경우에만 LLM을 호출합니다.

→ [역할별 입출력·정보 전달·재검색 한도](docs/01-multi-agent-architecture.md)

## 배포와 자동 운영

```mermaid
flowchart LR
    B[브라우저] --> C[Caddy / HTTPS]
    subgraph EC2[EC2 / Docker Compose]
      C --> W[React 화면 / Nginx]
      C --> A1[API 1]
      C --> A2[API 2]
      WD[watchdog] -. 상태 검사·제한 복구 .-> A1
      WD -. 상태 검사·제한 복구 .-> A2
    end
    A1 --> DB[(Supabase)]
    A2 --> DB
    WD --> SNS[SNS 이메일 알림]
```

| 자동화 | 실행 내용 |
| --- | --- |
| 코드 배포 | 운영 저장소 변경 → 테스트 → Docker 이미지 빌드·ECR 저장 → EC2 배포 → 상태·버전 확인 → 알림 |
| 장애 대응 | Caddy가 정상 API로 요청을 보내고, watchdog가 정해진 횟수·시간 안에서 복구 후 상태를 검사합니다. |
| 일일 공고 수집 | GitHub Actions가 매시간 17분에 확인하고, 한국시간 04:17 이후 당일 성공 기록이 없으면 수집합니다. |
| 임베딩 갱신 | 공고를 추가·갱신한 뒤 내용이 바뀌었거나 색인이 필요한 공고의 임베딩을 생성합니다. |

일일 수집·임베딩 갱신은 EC2를 거치지 않고 GitHub Actions에서 실행합니다. 당일 한 번 성공하면 이후 확인에서는 수집을 생략합니다. 예약 지연과 반복 실행의 미확인 사항은 보고서에 기록했습니다.

## 검증 결과

2026-12-17 기록 기준입니다. 아래 수치는 당시 실행 결과이며, 저장소의 실시간 상태 표시가 아닙니다.

| 검증 항목 | 확인 결과 | 기록 |
| --- | --- | --- |
| 백엔드 자동 테스트 | Ubuntu CI에서 223개 통과 | [CI 로그](docs/evidence/cicd/ci-native-linux-and-image.json) |
| 프론트 테스트·빌드 | 테스트 11개 통과, 이미지 빌드·배포 성공 | [실행 요약](docs/evidence/cicd/ci-and-service-checks.json) |
| 실제 EC2 장애·복구 | API 1 정지 중 API 2 응답 → 자동 재시작 → 준비 상태·요청 분산 재확인 | [복구 기록](docs/evidence/ec2-recovery/ec2-recovery-summary.json) |
| 상담 처리 | 실제 DB·LLM으로 조건 질문·후속 질문·전체 탐색 확인. 인증·저장은 테스트용 구현 사용 | [대화 테스트](docs/evidence/agents/chat-flow-checks.json) |
| 자동 수집 | 지연된 예약 실행 성공, 임베딩 23건 갱신·미색인 0건 | [예약·수집 기록](docs/evidence/data-refresh/schedule-fix-evidence.json) |
| 운영 알림 | 배포·수집·장애 복구 이메일 수신 | [알림 기록](docs/evidence/notifications/sns-email-receipt-evidence.json) |

<details>
<summary>추가 확인이 필요한 항목</summary>

- 실제 운영 롤백과 EC2 전체 장애는 시험하지 않았습니다. 같은 EC2의 API 2개로 서버 전체 장애를 해결할 수는 없습니다.
- 실제 브라우저 로그인부터 상담의 DB 저장까지 전체 흐름은 별도 확인이 필요합니다.
- CI/CD 실패·시간 초과 알림의 실제 수신과 일일 예약의 반복 실행 안정성은 미확인입니다.
- 실제 장애와 시험용 오류를 구분했으며, 부분 결과 안내를 복구 성공으로 집계하지 않았습니다.

</details>

## 제출 문서

| 문서 | 주요 내용 |
| --- | --- |
| [멀티 에이전트 아키텍처 설계서](docs/01-multi-agent-architecture.md) | 구조 선택, 역할별 입출력, 작업 전달·기억, 검색·검증 흐름 |
| [배포 및 장애 복구 보고서](docs/02-deployment-and-recovery.md) | 컨테이너 구성, 복구 한도, 실제 장애 시험, 복구 성공 비율 |
| [파이프라인 구현 결과 보고서](docs/03-cicd-results.md) | 검사·빌드·배포·알림, 실패 처리, 일일 수집·임베딩 갱신 |
| [검증 증거](docs/evidence/README.md) | 에이전트·수집·EC2·CI/CD·알림별 기록 |
| [과제 요구사항별 문서 위치](docs/README.md) | 요구사항과 보고서·증거 연결 |

발표 PPT와 시연 계정은 별도로 전달합니다.

## 기술 구성

| 영역 | 사용 기술 |
| --- | --- |
| 프론트엔드 | React · JavaScript · Vite · React Router |
| 백엔드·에이전트 | Python · FastAPI · LangGraph · OpenAI |
| 데이터·인증·검색 | Supabase · PostgreSQL · Supabase Auth · 임베딩 벡터 검색 |
| 배포·운영 | AWS EC2 · ECR · SSM · Docker Compose · Caddy · Nginx |
| 자동화·알림 | GitHub Actions · systemd watchdog · AWS SNS |

## 팀원

| 이름 | 주요 작업 |
| --- | --- |
| 김민철 · `joel10195` | 인증·상담 백엔드, 멀티 에이전트·검색 개선, 일일 자동 수집·임베딩 갱신 |
| 김수용 · `power9869` | AWS 배포·CI/CD·장애 복구·운영, 프론트 화면·API 연결 |
| 변건형 · `byeon2261` | 외부 공고 수집·검색 API, 데이터 통합·조건 대조, 상담 기록·프론트 연동 |

→ [팀원별 상세 작업과 커밋](docs/team-contributions.md)

## 로컬 실행

Python 3.11과 uv, Node.js 22.12 이상을 사용합니다. 각 `.env`의 실제 값은 별도로 설정합니다. 기존 `.env`가 있다면 덮어쓰지 마세요.

<details>
<summary>백엔드 실행</summary>

저장소 루트에서 실행합니다.

```powershell
cd backend
uv sync --locked
Copy-Item .env.example .env
# .env의 필요한 값을 설정한 뒤 실행
uv run --locked uvicorn app.main:app --reload
```

API 문서: `http://localhost:8000/docs`

DB·인증·모델 설정: [백엔드 환경변수 안내](backend/README.md#supabase-설정)

</details>

<details>
<summary>프론트엔드 실행</summary>

별도 터미널에서 저장소 루트를 기준으로 실행합니다.

```powershell
cd frontend
npm ci
Copy-Item .env.example .env
npm run dev
```

`frontend/.env`의 `VITE_API_BASE_URL=http://localhost:8000`으로 로컬 백엔드에 연결합니다. 주소를 비우면 예시 데이터 데모 모드로 동작합니다. 프론트에는 Supabase·OpenAI 비밀키를 넣지 않습니다.

</details>

<details>
<summary>테스트·빌드</summary>

각 프로젝트 폴더에서 실행합니다.

```sh
# backend/ — Linux 또는 WSL 권장
uv run --locked python -m unittest discover -s tests

# frontend/
npm test
npm run build
```

배포 테스트에 Linux 전용 `fcntl`·`os.chown`이 필요합니다. Windows 로컬 검증은 해당 OS 호출을 대체했으며, Ubuntu CI의 실행 결과는 별도로 보관했습니다. 실제 DB·LLM 통합 테스트는 [실행 안내](docs/tools/README.md)를 참고하세요.

Docker 빌드는 저장소 루트에서 실행합니다.

```sh
docker build -t jupjup-api ./backend
docker build -t jupjup-web ./frontend
```

</details>

## 저장소 안내

```text
backend/               백엔드·에이전트·수집·배포 코드
  └─ .github/workflows/  백엔드 운영 workflow 원본
frontend/              사용자 화면
  └─ .github/workflows/  프론트 운영 workflow 원본
docs/
  ├─ 01~03 보고서      설계·복구·파이프라인 보고서
  ├─ evidence/         유형별 검증 기록
  ├─ tools/            통합 테스트 실행 도구
  └─ source-history.json  원본 커밋·버전 정보
.github/actions-policy.md      제출 저장소의 Actions 정책
```

프로젝트별 실행 설명은 [백엔드 README](backend/README.md)와 [프론트 README](frontend/README.md)에 있습니다. 프론트 README에는 초기 데모 설명도 남아 있으므로 현재 구현·테스트 범위는 제출 보고서를 기준으로 확인하세요.

<details>
<summary>운영 저장소와 제출 저장소 구분</summary>

이 제출 저장소는 Actions를 비활성화했고 루트 `.github/workflows/`에 실행 파일을 두지 않았습니다. 운영 workflow는 `backend/.github/workflows/`와 `frontend/.github/workflows/`에 보관했습니다. 운영 비밀키와 AWS 권한은 옮기지 않았습니다.

실제 배포와 일일 수집은 기존 운영 저장소에서 실행합니다. 아래 저장소·Actions 링크는 접근 권한이 필요합니다.

| 운영 저장소 | 실행 기록 |
| --- | --- |
| [백엔드](https://github.com/joel10195/aio-03-p3-1team-backend) | [백엔드 Actions](https://github.com/joel10195/aio-03-p3-1team-backend/actions) |
| [프론트](https://github.com/joel10195/aio-03-p3-1team-frontend) | [프론트 Actions](https://github.com/joel10195/aio-03-p3-1team-frontend/actions) |

</details>

<details>
<summary>원본 커밋 이력 보존</summary>

백엔드 main 48개, 프론트 main 75개 원본 커밋을 포함합니다. 이력을 재작성하거나 squash하지 않고, 파일 이동과 두 이력의 병합 커밋을 추가했습니다. 원본 커밋 ID·작성자·메시지는 유지됩니다.

| 프로젝트 | 가져온 main 커밋 |
| --- | --- |
| 백엔드 | `a687946e92be6fded14f6fff57635a495659d72a` |
| 프론트 | `abf1a8dd7c8f445e4348cddffd62fc17b6112288` |

과거 커밋의 파일은 당시 원래 루트 경로에 있으며 통합 이후부터 `backend/`·`frontend/`로 나뉩니다. [원본 이력 정보](docs/source-history.json)에 버전과 커밋 수를 기록했습니다.

```sh
git merge-base --is-ancestor a687946e92be6fded14f6fff57635a495659d72a main
git merge-base --is-ancestor abf1a8dd7c8f445e4348cddffd62fc17b6112288 main
git log --all --graph --oneline
```

</details>
