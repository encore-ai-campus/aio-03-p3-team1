# 팀원별 역할과 주요 작업

팀원별 담당 작업과 관련 커밋을 정리했다. 작업 이력은 백엔드 main 48개, 프론트 main 75개 커밋을 기준으로 한다.

| 팀원 | GitHub 계정 | 주요 작업 |
| --- | --- | --- |
| 김민철 | `joel10195` | 인증·상담 API, LangGraph 역할별 LLM 판단·검증 피드백 재검색, 지역 해석, 하이브리드 검색·모델 비용/지연 최적화, 6건 미리보기·전체 탐색 연결, 소득 구간 오류 수정, 일일 수집·색인·예약 보완. PR 병합·제출 저장소 통합 |
| 김수용 | `power9869` | **배포·운영 담당**. AWS EC2·Docker·Compose·HTTPS, 백엔드 2개 요청 분산, 배포·복구·운영 알림·CI/CD. React 화면·라우팅·API 연결·신청 준비·서류·저장/일정 UI와 상담 정확도 보완 |
| 변건형 | `byeon2261` (`G.H. Byeon`) | 외부 공고 수집·검색 API, `notice` 데이터 통합·테이블 구조 일치, 조건 코드 대조·개인화 추천, 단계별 실행 저장·누락 조건 질문, 서류 종류 예외 처리. 프론트 추천 API·프로필 복원·답변 렌더링·선택 버튼 연결 |

## 커밋 수

| 팀원 | 백엔드 작업 커밋 | 프론트 작업 커밋 | 작업 커밋 합계 | 병합 포함 합계 |
| --- | ---: | ---: | ---: | ---: |
| 김민철 | 18 | 7 | 25 | 64 |
| 김수용 | 10 | 33 | 43 | 46 |
| 변건형 | 8 | 4 | 12 | 13 |

작업 커밋 수는 병합 커밋을 제외한 값이다. 운영 저장소의 main에 반영된 작업만 집계했으며, 제출 저장소의 통합·문서 커밋은 제외했다. `author_name=joel10195`인 작업은 김민철의 이력에 포함했다. 커밋 수는 기여율을 의미하지 않으며 회의·발표 준비 등은 집계에 포함되지 않는다.

## 주요 작업 커밋

### 김민철

- [fe2028b](https://github.com/encore-ai-campus/aio-03-p3-team1/commit/fe2028b54d26b19f937c67a3cd2b56aacaf3ad72) — backend: add: 멀티에이전트 하이브리드 검색 도입 및 llm api 비용 최적화
- [1c384e6](https://github.com/encore-ai-campus/aio-03-p3-team1/commit/1c384e603a04459d7f6ab7c77ea8fac214a04a12) — backend: add: 일일공고 자동 수집, 임베딩 갱신

### 김수용

- [c6cd0d9](https://github.com/encore-ai-campus/aio-03-p3-team1/commit/c6cd0d91517aca42b28fa334a790d5fe2a1b46d5) — backend: feat: AWS EC2 배포 구성 추가 (Docker, Compose, HTTPS)
- [60d2d12](https://github.com/encore-ai-campus/aio-03-p3-team1/commit/60d2d124a9864da4761bc55e40a9ca6fbaf417a0) — backend: feat: 서비스 자동 복구와 배포 실패 시 자동 되돌리기 추가
- [6c3e9f1](https://github.com/encore-ai-campus/aio-03-p3-team1/commit/6c3e9f1b327622590d1dee7d13ab2021ddc3d2c4) — backend: feat: 백엔드 2개 요청 분산과 배포·복구 검증 강화
- [30a8a8e](https://github.com/encore-ai-campus/aio-03-p3-team1/commit/30a8a8e60ec467107c2d6672bb653abe2e7749a6) — frontend: feat: 프런트를 백엔드 API에 연결 (혜택 목록·판정, 내 조건, 저장 상태, LangGraph 상담)

### 변건형

- [060f376](https://github.com/encore-ai-campus/aio-03-p3-team1/commit/060f3764b3c6af3c14fd58fd6d9afe53b70f1c8a) — backend: feat: 공고 수집(POST /api/v1/collections)·검색(GET /api/v1/notices) API 추가
- [1b303c0](https://github.com/encore-ai-campus/aio-03-p3-team1/commit/1b303c083f1d967c7e49232cd7028e4cf31b96af) — backend: refactor: 공고 검색·수집을 Supabase notice 테이블로 통일
- [4df1b48](https://github.com/encore-ai-campus/aio-03-p3-team1/commit/4df1b48663a4e881db121f837273888e6c47f9b6) — backend: feat: 상담 단계를 실행 중에 바로 저장해 중간 실패에도 기록을 남김
- [53a8adc](https://github.com/encore-ai-campus/aio-03-p3-team1/commit/53a8adc8fb804e7c36311c39eec03a2cd69bd574) — backend: feat: 지원조건 코드로 조건 일치를 판정하고 탐색 '조건 일치' 필터를 추천과 맞춤

## 운영 담당·AI 보조 작업

운영 장애와 복구 실패는 김수용이 먼저 확인한다. SNS 이메일로 대상 서비스·오류·복구 결과를 받고, 원인에 따라 백엔드·데이터 담당자와 조치한다.

AI 코딩 도구를 구현·수정·테스트·문서 작성에 활용했다. 서비스 내 LLM 에이전트는 검색 계획과 결과 검증을 맡고, watchdog는 정해진 규칙에 따라 컨테이너를 복구한다. 실제 EC2 장애 시험은 팀원이 실행했으며 터미널 출력과 알림 캡처를 보관했다. 사람과 AI의 코드 작성 비율은 별도로 측정하지 않았다.

전체 작업 이력은 [contribution-history.json](evidence/provenance/contribution-history.json)에 있다.
