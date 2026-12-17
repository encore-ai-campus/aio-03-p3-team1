# 팀원별 기여와 작업 검토 범위

작성 기준: 제출한 원본 백엔드 main 48개·프론트 main 75개 커밋. 이름–계정 매핑과 배포 담당은 사용자가 확인했다. GitHub에 연결되지 않은 `author_name=joel10195` 커밋은 김민철 계정으로 묶되 원본 metadata에 그 근거를 남겼다. 커밋 작성자 이메일은 문서에 싣지 않았다.

| 팀원 | 확인된 계정 | 커밋에서 확인되는 주요 작업 |
| --- | --- | --- |
| 김민철 | `joel10195` | 인증·상담 API, LangGraph 역할별 LLM 판단·검증 피드백 재검색, 지역 해석, 하이브리드 검색·모델 비용/지연 최적화, 6건 미리보기·전체 탐색 연결, 소득 구간 오류 수정, 일일 수집·색인·예약 보완. PR 병합·제출본 통합 이력도 있음 |
| 김수용 | `power9869` | **배포·운영 담당(사용자 확인)**. AWS EC2·Docker·Compose·HTTPS, 백엔드 2개 요청 분산, 배포·복구·운영 알림·CI/CD. React 화면·라우팅·API 연결·신청 준비·서류·저장/일정 UI와 상담 정확도 보완 |
| 변건형 | `byeon2261` (`G.H. Byeon`) | 외부 공고 수집·검색 API, `notice` 데이터 통합·스키마 정합, 조건 코드 대조·개인화 추천, 단계별 실행 저장·누락 조건 질문, 서류 종류 예외 처리. 프론트 추천 API·프로필 복원·답변 렌더링·선택 버튼 연결 |

## 집계 방법

| 팀원 | 백엔드 non-merge | 프론트 non-merge | non-merge 합계 | merge 포함 합계 |
| --- | ---: | ---: | ---: | ---: |
| 김민철 | 18 | 7 | 25 | 64 |
| 김수용 | 10 | 33 | 43 | 46 |
| 변건형 | 8 | 4 | 12 | 13 |

집계는 원본 main의 Git 이력이며 임시 CI 시험 PR처럼 main에 머지되지 않은 브랜치는 포함하지 않는다. 제출 저장소에서 추가한 파일 이동·이력 병합·보고서 커밋도 위 수치에서 제외한다. 커밋 수는 작업 크기·시간·기여율을 뜻하지 않는다. 페어 작업·회의·발표 준비처럼 Git에 남지 않은 활동과 실제 검토자 지정은 이 자료만으로 확정하지 않았다.

## 대표 근거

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

운영 장애·복구 실패의 1차 확인 담당은 배포 담당 김수용이다. 코드상 SNS는 구독 확인을 완료한 이메일로 알리고, 실제 수신은 메일 캡처로 확인했다. 이 문서에는 수신 주소·구독 식별자를 싣지 않는다. 백엔드·데이터 이슈의 후속 분담은 해당 작업 이력을 참고해 팀 내에서 결정한다.

AI 코딩 도구는 구현·수정·시험 실행·문서 초안 정리에 사용했다. 역할별 판단은 프로젝트의 LLM 에이전트이며, 개발 보조 AI와 운영 watchdog는 서로 다른 책임이다. 실제 EC2 장애 주입·상태 재검증은 사용자가 수행했고, 제공한 터미널 출력·메일 캡처를 증거로 정리했다. Git 작성자 수치만으로 사람의 직접 작성량과 AI 생성량을 분리할 수 없다. 보고서의 사실 판단은 코드·실행 기록을 근거로 하며, 시험하지 않은 범위는 미확인으로 남긴다.

전체 근거 목록은 [contribution-history.json](evidence/provenance/contribution-history.json)에 있다.
