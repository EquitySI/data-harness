# data-harness: install the `dh` command + skills into every agent harness + the data lake in ~/.cache/equitysi-dh
#
#   make install               command (uv tool), skills in every detected harness (Claude Code, Codex, omp, Hermes, OpenCode, ...), data download
#   make install SKIP_DATA=1   everything except the (hours-long) data download; fetch later with `dh update`
#   make install AGENT=claude,codex      only these harnesses (`dh agents` lists all 55);  ALL=1 = every known harness
#   make update                download the latest data (incremental)
#   make snapshot              pack the lake into snapshot/ (gzip chunks < 90 MB + checksums) to commit; make install unpacks it
#   make restore               unpack snapshot/ over the lake (FORCE=1 to overwrite existing data)
#   make uninstall             remove skills, plugins, the data lake and the command
#   make up                    web dashboard + CLI in Docker on http://localhost:9876 (reads the lake in ~/.cache/equitysi-dh);  make down
#   make web                   dashboard from source = `dh web` (needs node >= 22): http://localhost:9876;  DH_PORT / DH_HOST change it
#   make web-dev               the same with the Next.js dev server (hot reload)
#   make tui                   terminal UI (dh tui)
#   make status | test | validate | generate
#
# Nothing to configure: data lives in ~/.cache/equitysi-dh. Environment variables exist only for data sources that need an
# account (DH_FRED_API_KEY, optional) - see skills/<data-skill>/references/sources.md - and for `dh web` (DH_HOST, DH_PORT).
SHELL := /bin/bash
BIN   := $(shell uv tool dir --bin 2>/dev/null || echo $(HOME)/.local/bin)
DH    := $(BIN)/dh
FLAGS := $(if $(ALL),--all,$(if $(AGENT),--agent $(AGENT),--detected)) $(if $(SKIP_DATA),--no-data) $(if $(NO_PLUGIN),--no-plugin) $(if $(DRY_RUN),--dry-run)

.PHONY: install uninstall update status test validate generate agents up down web web-dev tui snapshot restore

install:
	@command -v uv >/dev/null || { echo "uv is required: https://docs.astral.sh/uv/"; exit 1; }
	uv tool install --force --editable .
	$(DH) skills generate >/dev/null
	$(DH) install $(FLAGS)
	@echo; echo "installed. Try:  dh doctor   |   /dh:manager in your agent   |   dh find 'brent crude'"
	@case ":$$PATH:" in *":$(BIN):"*) ;; *) echo "note: add $(BIN) to PATH to use the dh command";; esac

uninstall:
	@if [ -x "$(DH)" ]; then $(DH) uninstall --yes; else uv run dh uninstall --yes; fi

update:
	$(DH) update

snapshot:
	@if [ -x "$(DH)" ]; then $(DH) snapshot; else uv run dh snapshot; fi

restore:
	@if [ -x "$(DH)" ]; then $(DH) restore $(if $(FORCE),--force); else uv run dh restore $(if $(FORCE),--force); fi

status:
	$(DH) doctor

validate:
	$(DH) validate

generate:
	$(DH) skills generate

agents:
	$(DH) agents

test:
	uv run pytest -q

up:
	docker compose up -d --build
	@echo; echo "dashboard: http://localhost:$${DH_PORT:-9876}   |   CLI inside: docker compose exec dh dh watch"

down:
	docker compose down

web:
	uv run dh web

web-dev:
	uv run dh web --dev

tui:
	uv run dh tui
