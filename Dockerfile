# 1. uv가 설치된 경량화 빌드 스테이지
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS builder

WORKDIR /app

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_CACHE_DIR=/root/.cache/uv

# 의존성 파일 먼저 복사하여 도커 레이어 캐싱 활용
COPY pyproject.toml uv.lock* ./

# 프로젝트 의존성 패키지 우선 설치
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

# 전체 소스 코드 복사 및 설치 완료
COPY . /app
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

# 2. 실행용 최종 스테이지
FROM python:3.12-slim-bookworm AS runner

WORKDIR /app

# opencv-python 실행 시 필요한 OS 시스템 라이브러리 설치
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Builder 스테이지에서 생성된 .venv 및 소스코드 복사
COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app /app

ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 8000

# 기본 실행 명령어 (필요 시 streamlit 등으로 변경)
# CMD ["fastapi", "run", "main_front.py", "--port", "8000"]
# Streamlit 실행용으로 수정
CMD ["streamlit", "run", "main_front.py", "--server.port", "8501", "--server.address", "0.0.0.0"]
