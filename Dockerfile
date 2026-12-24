FROM python:3.12-slim AS development
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv
RUN apt-get update \
    && apt-get install -y --no-install-recommends git build-essential ca-certificates \
    && rm -rf /var/lib/apt/lists/*
ENV UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv UV_PYTHON_DOWNLOADS=never
ENV PATH="/opt/venv/bin:$PATH"
WORKDIR /workspace
CMD ["bash"]

FROM development AS dependencies
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev --no-editable

FROM python:3.12-slim
RUN useradd --create-home researcher
WORKDIR /app
ENV PATH="/opt/venv/bin:$PATH" TAU2_DATA_DIR=/app/data LITELLM_LOCAL_MODEL_COST_MAP=True
COPY --from=dependencies /opt/venv /opt/venv
COPY third_party/tau2-bench/data ./data
COPY migrations ./migrations
COPY alembic.ini ./
USER researcher
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn stand.api.main:app --host 0.0.0.0 --port 8000"]
