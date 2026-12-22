FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /bin/uv
WORKDIR /srv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY apps/api apps/api
COPY apps/orchestrator apps/orchestrator
COPY apps/workers apps/workers
COPY apps/sandbox/headers.py apps/sandbox/__init__.py apps/sandbox/
COPY packages packages
COPY prompts prompts
COPY evals/fixtures evals/fixtures
ENV PATH="/srv/.venv/bin:$PATH" PYTHONPATH=/srv/apps/api:/srv/apps:/srv/packages
USER nobody
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
