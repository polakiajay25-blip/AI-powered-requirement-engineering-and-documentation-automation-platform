# syntax=docker/dockerfile:1.7
ARG PYTHON_VERSION=3.12

# ---------------------------------------------------------------- builder ----
FROM python:${PYTHON_VERSION}-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

WORKDIR /build
COPY pyproject.toml README.md ./
COPY src/ ./src/
RUN pip install .

# ---------------------------------------------------------------- runtime ----
FROM python:${PYTHON_VERSION}-slim AS runtime

ARG APP_UID=10001
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    DOCUAI_ROOT=/app \
    HF_HOME=/app/data/hf-cache

RUN useradd --uid "${APP_UID}" --create-home --shell /usr/sbin/nologin docuai

WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY config/ ./config/
COPY documents/ ./documents/
COPY streamlit_app.py ./
RUN mkdir -p data logs && chown -R docuai:docuai /app

USER docuai

EXPOSE 8000 8501

# Default process: REST API. The UI service overrides the command (see docker-compose.yml).
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.getenv(\"DOCUAI_API__PORT\", \"8000\")}/health', timeout=4)"

CMD ["docuai", "serve"]
