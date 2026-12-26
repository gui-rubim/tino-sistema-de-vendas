FROM python:3.13-slim AS base
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PATH="/app/.venv/bin:$PATH"
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev

FROM base AS testes
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked
COPY . .
CMD ["pytest", "-p", "no:cacheprovider"]

FROM base AS producao
RUN useradd --system --user-group --no-create-home tino
# Com dono, porque há máquinas em que o git baixa os arquivos sem leitura para os outros.
COPY --chown=tino:tino . .
USER tino
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn --factory app.main:criar_app --host 0.0.0.0 --port 8000"]
