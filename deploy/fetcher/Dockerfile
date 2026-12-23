# The cover fetcher (design: cover-attach D5). The build context is
# deploy/fetcher/, whose app/ folder `mise run deploy:fetcher-context` fills
# with pyproject.toml, uv.lock and scripts/fetch/ (deploy:sync runs it first).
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

COPY app/scripts/fetch scripts/fetch

# It reads untrusted bytes from the open internet, so it runs as a system
# user with no home; the venv's python is called directly, since uv would
# want a writable cache.
RUN useradd --system --no-create-home fetcher
USER fetcher

CMD ["/app/.venv/bin/python", "scripts/fetch", "serve"]
