# 통합 시험 재현 도구

이 도구는 보고서의 실제 LLM·공개 공고 DB 통합 시험을 같은 구조로 재현한다. 제출 당시 결과는 `docs/evidence/`에 보관했다. 다시 실행하면 모델 응답과 공고 갱신에 따라 결과가 달라질 수 있다.

## 기본 자동 시험

아래 명령은 백엔드 폴더에서 실행한다. 실제 외부 API나 유료 모델을 호출하지 않는 자동 시험이다. 배포 테스트가 Linux 전용 함수를 사용하므로 전체 테스트는 Linux 또는 WSL에서 실행한다.

```bash
cd backend
uv sync --locked
uv run --locked python -m unittest discover -s tests
```

## 실제 DB·LLM 통합 테스트

`backend/.env`에 유효한 `DATABASE_URL`, `OPENAI_API_KEY`, `OPENAI_MODEL`을 설정한다. 실제 DB 시험의 하이브리드 검색에는 기존 `notice_embeddings`가 필요하다. 공개 공고를 조회하고 사용자 조건은 테스트용 예시를 사용한다. 대화 API 시험에서는 인증과 대화 저장을 테스트용 메모리 구현으로 대체한다. 실제 사용자 로그인·대화 영구 저장을 검증하는 도구는 아니다.

실제 OpenAI 호출 비용이 발생하므로 `--run-live`를 명시해야 실행된다. 결과는 기본 OS 임시 폴더에 저장하고 경로를 출력한다. `--output-dir`로 다른 출력 폴더를 지정할 수 있다. 기존 제출 증거 파일을 덮어쓰지 않는 별도 폴더를 사용한다.

```bash
# backend/에서 실행
uv run --locked python ../docs/tools/verify_live_workflow.py --run-live
uv run --locked python ../docs/tools/verify_chat_flow.py --run-live
```

첫 번째 도구는 테스트용 공고와 실제 LLM으로 정상 처리·일시 조회 오류·지속 조회 오류·검증 함수 오류·공격 입력을 시험한다. 실제 공고 DB 조회도 별도 사례로 실행한다. 오류는 시험용 도구/함수에 주입하며 기관·운영 DB를 중단하지 않는다. 두 번째 도구는 자기소개·분야 질문·결과·이전 공고 후속 질문·전체 조회 API를 실행한다.

원본 데이터를 수집·갱신하거나 기존 대화·회원 데이터를 쓰는 명령은 포함하지 않는다. 예시 질문을 실제 개인의 민감정보로 바꾸지 않는다. 키 값이나 예외 원문을 출력하지 않고, 답변 전문을 증거 JSON에 저장하지 않는다. `--help`는 API 호출 없이 옵션만 보여준다. EC2 실제 장애 시험은 별도로 운영 담당과 진행한다.
