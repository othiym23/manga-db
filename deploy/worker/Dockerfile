# The discovery worker (design: discovery-workers D9). The build context is
# deploy/worker/, whose app/ folder `mise run deploy:worker-context` fills with
# pyproject.toml, uv.lock, scripts/load/ and scripts/discover/ (deploy:sync
# runs it first).
FROM python:3.14-slim

# uv, pinned to the version the lockfile was made with.
COPY --from=ghcr.io/astral-sh/uv:0.13.14 /uv /usr/local/bin/uv

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY app/pyproject.toml app/uv.lock ./
# The project has no build system: install only its dependencies.
RUN uv sync --locked --no-dev --no-install-project

COPY app/scripts/load scripts/load
COPY app/scripts/discover scripts/discover

CMD ["uv", "run", "--no-sync", "python", "scripts/discover", "schedule"]
