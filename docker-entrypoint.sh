#!/bin/sh
# `dh serve` keeps Python and DuckDB warm for the web app (it falls back to spawning `dh api` if this is down).
set -e
dh serve --host 127.0.0.1 --port 8787 &
exec node /app/web/server.js
