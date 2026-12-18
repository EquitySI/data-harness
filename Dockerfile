# syntax=docker/dockerfile:1
#
# One image: the `dh` CLI (Python) + the web dashboard (Next.js). `dh web` starts both: the JSON API and the prebuilt dashboard.
# The data lake is never part of the image: it is mounted from the host (~/.cache/equitysi-dh).
#
#   docker compose up -d --build           dashboard on http://localhost:9876   (DH_PORT=<port> to change it)
#   docker compose exec dh dh watch        the CLI inside the container
#   docker compose exec dh dh update       download the latest data into the mounted lake

# ---- Python environment (locked) ------------------------------------------------------------------
FROM python:3.12-slim-bookworm AS py
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/app/.venv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src/ ./src/
RUN uv sync --frozen --no-dev

# ---- Web build ------------------------------------------------------------------------------------
FROM node:22-bookworm-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN DH_STANDALONE=1 npm run build

# ---- Runtime --------------------------------------------------------------------------------------
FROM python:3.12-slim-bookworm AS run
ENV PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:$PATH" NODE_ENV=production DH_HOST=0.0.0.0 DH_PORT=9876 HOME=/home/dh DH_NO_DAEMON=1
COPY --from=web /usr/local/bin/node /usr/local/bin/node
WORKDIR /app
COPY --from=py /app/.venv ./.venv
COPY pyproject.toml README.md ./
COPY src/ ./src/
COPY catalog/ ./catalog/
COPY skills/ ./skills/
COPY --from=web /web/.next/standalone ./web
COPY --from=web /web/.next/static ./web/.next/static
COPY --chmod=0755 docker-entrypoint.sh /app/docker-entrypoint.sh
# DH_NO_DAEMON=1: `docker compose exec dh dh ...` runs in-process; a daemon socket would land in the lake directory that the host shares with the container
# runs as the host user (compose `user:`); everything must be readable by anyone, HOME writable
RUN mkdir -p /home/dh/.cache && chmod -R a+rwX /home/dh && chmod -R a+rX /app
EXPOSE 9876
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD node -e "fetch('http://127.0.0.1:'+(process.env.DH_PORT||9876)+'/api/healthz').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"
ENTRYPOINT ["/app/docker-entrypoint.sh"]
