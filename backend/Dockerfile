# 백엔드 API 이미지. 비밀값(.env)은 이미지에 넣지 않고 실행할 때 연결한다.
FROM ghcr.io/astral-sh/uv:0.13.13 AS uv

FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app

# 의존성 파일을 먼저 복사해, 코드만 바뀌면 패키지 설치를 다시 하지 않는다.
COPY --from=uv /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-cache --python /usr/local/bin/python

COPY app ./app

# uid 1000은 EC2 Ubuntu 기본 사용자와 같아서, 권한 600인 .env를 읽을 수 있다.
RUN useradd --uid 1000 --create-home app
USER app
ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
# 교체할 때 처리 중인 상담이 끝날 시간을 준다. compose.yaml의 stop_grace_period보다 짧아야 한다.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-graceful-shutdown", "50"]
