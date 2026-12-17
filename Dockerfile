# syntax=docker/dockerfile:1

# Node.js 20 runtime for the Marp CLI.
FROM node:20-bookworm-slim AS node-runtime

FROM python:3.10-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    HOME=/home/banddeck \
    BAND_DECK_DATA_DIR=/app/data \
    CHROME_PATH=/usr/bin/chromium \
    CHROME_NO_SANDBOX=1 \
    CHROME_DISABLE_GPU=1

# Chromium renders PDF and PPTX exports for the Marp CLI.
RUN apt-get update \
    && apt-get install -y --no-install-recommends chromium fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

# Copy Node.js 20 and npm from the official Node image.
COPY --from=node-runtime /usr/local/bin/node /usr/local/bin/node
COPY --from=node-runtime /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
    && npm install -g @marp-team/marp-cli@4.5.1 \
    && npm cache clean --force

# uv installs the exact Python dependencies from uv.lock.
COPY --from=ghcr.io/astral-sh/uv:0.11.14 /uv /uvx /bin/

WORKDIR /app

COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project --no-cache

COPY . .

RUN groupadd --gid 10001 banddeck \
    && useradd --uid 10001 --gid banddeck --home-dir /home/banddeck \
        --no-create-home --shell /usr/sbin/nologin banddeck \
    && mkdir -p /home/banddeck /app/data/saved_slides /app/data/runs /app/data/exports \
    && chown -R banddeck:banddeck /home/banddeck /app/data \
    && chmod 0755 /app/docker-entrypoint.sh

EXPOSE 5000

ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:${PORT:-5000} --workers ${WEB_CONCURRENCY:-1} --threads ${GUNICORN_THREADS:-4} --timeout ${GUNICORN_TIMEOUT:-120} --access-logfile - --error-logfile - src.main:app"]
