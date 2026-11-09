# syntax=docker/dockerfile:1
#
# One image: the `dh` CLI (Python) + the web dashboard (Next.js), which calls the CLI.
# The data lake is never part of the image: it is mounted from the host (~/.cache/equitysi-dh).
#
#   docker compose up -d --build           dashboard on http://localhost:3200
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
RUN npm run build

# ---- Runtime --------------------------------------------------------------------------------------
FROM python:3.12-slim-bookworm AS run
ENV PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:$PATH" NODE_ENV=production PORT=3000 HOSTNAME=0.0.0.0 HOME=/home/dh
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
# runs as the host user (compose `user:`); everything must be readable by anyone, HOME writable
RUN mkdir -p /home/dh/.cache && chmod -R a+rwX /home/dh && chmod -R a+rX /app
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD node -e "fetch('http://127.0.0.1:3000/api/health').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"
ENTRYPOINT ["/app/docker-entrypoint.sh"]
