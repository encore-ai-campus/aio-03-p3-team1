# 줍줍 AI — 1팀 제출 저장소

정부24·기업마당의 지원 공고를 검색하고, 사용자 조건을 대화로 확인해 혜택 후보와 추천 근거를 안내하는 서비스입니다. FastAPI·LangGraph 백엔드와 React·Vite 프론트엔드의 원본 Git 이력을 합친 **과제 제출용 저장소**입니다.

- 교과목: 멀티 에이전트 협업 및 서비스 운영
- 프로젝트: 에러 자가 치유(AutoHealing) 워크플로우
- 서비스 주소: [줍줍 AI](https://jupjup-ai.duckdns.org)
- 백엔드 운영 저장소: [aio-03-p3-1team-backend](https://github.com/joel10195/aio-03-p3-1team-backend)
- 프론트 운영 저장소: [aio-03-p3-1team-frontend](https://github.com/joel10195/aio-03-p3-1team-frontend)

## 제출 보고서와 실행 증거

- [멀티 에이전트 아키텍처 설계서](docs/01-multi-agent-architecture.md)
- [배포 및 장애 복구 보고서](docs/02-deployment-and-recovery.md)
- [파이프라인 구현 결과 보고서](docs/03-cicd-results.md)
- [과제 기준 대조·문서 안내](docs/README.md) · [검증 증거](docs/evidence/README.md) · [팀원별 기여](docs/team-contributions.md)

실제 EC2 단일 API 장애·자동 복구·readiness·분산 재개·이메일 수신을 확인했습니다. 모의 장애와 실제 시험을 구분하며, 일일 예약의 반복 안정성은 미확인으로 남깁니다. 발표 PPT는 팀에서 별도 준비합니다.

## 저장소 구성

```text
backend/                    FastAPI·LangGraph·Supabase·수집·임베딩·배포 설정
frontend/                   React·Vite 사용자 화면
backend/.github/workflows/  백엔드 운영 workflow 원본 보관
frontend/.github/workflows/ 프론트 운영 workflow 원본 보관
docs/source-history.json    가져온 원본 커밋·트리·커밋 수
.github/README.md           제출 저장소의 Actions 비활성화 정책
```

백엔드 상세 실행·API·배포 설명은 [backend/README.md](backend/README.md), 프론트 구성은 [frontend/README.md](frontend/README.md)를 참고하세요. 각 프로젝트 내부의 상대 경로는 해당 프로젝트 폴더를 기준으로 합니다. `frontend/README.md`에는 초기 데모 단계의 설명도 남아 있으며, 현재 API 연결·검증 범위는 위 제출 보고서에 정리했습니다.

## 주요 구현

- 슈퍼바이저 → 개인 혜택·사업자 지원 담당 → 독립 검증 → 답변으로 이어지는 LangGraph 협업. 검증 결과에 따라 한도가 있는 재검색을 수행합니다.
- 자연어 조건·지역 확인, 필요한 조건만 추가 질문, 이전 공고 후속 질문, 추천 후보와 확인 필요 후보 구분.
- 공고 SQL 검색과 임베딩 벡터 검색을 결합한 하이브리드 검색. 내용이 바뀐 공고만 임베딩을 갱신합니다.
- Supabase Auth와 사용자 조건·관심 혜택·서류 체크·상담 컨텍스트 저장.
- EC2에서 Caddy·화면·백엔드 2개를 실행하고, 상태 확인·요청 분산·제한된 watchdog 복구를 수행합니다.
- 운영 저장소의 GitHub Actions로 시험·이미지 빌드·배포·상태 확인·SNS 알림을 연결합니다. 일일 수집은 별도 Actions에서 실행합니다.

## 로컬 실행

Python 3.11과 uv, Node.js 22.12 이상을 사용합니다. 아래 명령은 저장소 루트에서 시작합니다. DB·API 키 등 실제 값은 별도로 제공받아 각 `.env`에 설정하며, 비밀값은 커밋하지 않습니다.

백엔드:

```powershell
cd backend
uv sync --locked
Copy-Item .env.example .env
# .env의 필요한 값을 설정한 뒤 실행
uv run --locked uvicorn app.main:app --reload
```

API 문서는 `http://localhost:8000/docs`에서 확인합니다. 실제 DB·인증·모델 기능에는 [백엔드 환경변수 안내](backend/README.md#supabase-설정)가 필요합니다.

다른 터미널에서 프론트엔드를 실행합니다.

```powershell
cd frontend
npm ci
Copy-Item .env.example .env
npm run dev
```

`frontend/.env`의 `VITE_API_BASE_URL=http://localhost:8000`으로 로컬 백엔드를 사용합니다. 프론트에는 Supabase·OpenAI 비밀키를 넣지 않습니다. 이 주소를 비우면 예시 데이터 기반 데모 모드가 됩니다. 기존 `.env`가 있다면 복사하지 말고 설정을 확인하세요.

## 검사·빌드

각 프로젝트 폴더에서 실행합니다.

```powershell
# backend/ — 실제 DB·유료 API를 사용하지 않는 자동 테스트
uv run --locked python -m unittest discover -s tests

# frontend/
npm test
npm run build
```

배포 프로그램 시험에는 Linux의 `fcntl`·`os.chown`이 필요하므로 백엔드 전체 테스트는 Linux 또는 WSL 환경을 권장합니다. GitHub의 기존 CI는 Ubuntu에서 실행합니다. 통합 확인 중 Windows에서는 해당 OS 호출만 대체해 테스트를 검증했습니다.

Docker 빌드의 컨텍스트는 각 하위 폴더입니다.

```sh
docker build -t jupjup-api ./backend
docker build -t jupjup-web ./frontend
```

## 운영과 제출의 구분

**이 제출 저장소에서는 GitHub Actions를 실행하지 않습니다.** 저장소 설정에서 Actions를 비활성화했으며 루트 `.github/workflows/`에도 실행 파일을 두지 않았습니다. workflow 구현 파일은 프로젝트 하위 폴더에 원본 그대로 보관합니다. Secrets·AWS OIDC 권한을 제출 저장소로 이전하지 않았습니다.

실제 배포는 기존 운영 저장소에서 수행합니다. 공고 수집은 매시간 17분 확인 후 한국시간 오전 4시 17분 이후 당일 성공 기록이 없을 때 실행하도록 구성했으며, 예약 지연과 근시각 시험의 미확인 결과는 보고서에 기록했습니다. 운영 실행 기록은 [백엔드 Actions](https://github.com/joel10195/aio-03-p3-1team-backend/actions)와 [프론트 Actions](https://github.com/joel10195/aio-03-p3-1team-frontend/actions)에 있습니다. 운영 저장소의 접근 권한이 필요한 링크입니다.

## 원본 커밋 이력 보존

백엔드 main의 48개, 프론트 main의 75개 원본 커밋을 포함합니다. 기존 커밋을 squash하거나 filter-repo로 재작성하지 않고, 파일 이동 커밋과 공통 조상이 없는 이력의 merge commit을 추가했습니다. 원본 커밋 ID·작성자·메시지는 유지됩니다.

| 프로젝트 | 가져온 main 커밋 | 현재 경로 |
| --- | --- | --- |
| 백엔드 | `a687946e92be6fded14f6fff57635a495659d72a` | `backend/` |
| 프론트 | `abf1a8dd7c8f445e4348cddffd62fc17b6112288` | `frontend/` |

과거 원본 커밋을 열면 당시 파일은 원래 루트 경로에 있습니다. `backend/`·`frontend/` 경로는 통합 과정의 이동 커밋부터 적용됩니다. [원본 이력 정보](docs/source-history.json)에 가져온 Git 트리와 커밋 수를 기록했습니다.

다음 명령은 두 원본 이력이 현재 main의 조상으로 보존되었는지 확인합니다. 각각 종료 코드 0이면 포함된 것입니다.

```sh
git merge-base --is-ancestor a687946e92be6fded14f6fff57635a495659d72a main
git merge-base --is-ancestor abf1a8dd7c8f445e4348cddffd62fc17b6112288 main
git log --all --graph --oneline
```
