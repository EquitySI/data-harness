# dth: install the `dth` command + skills into every agent harness + the data lake in ~/.lazyquant/dth
#
#   make install               command (uv tool), skills in every detected harness (Claude Code, Codex, omp, Hermes, OpenCode, ...), data download
#   make install SKIP_DATA=1   everything except the (hours-long) data download; fetch later with `dth update`
#   make install AGENT=claude,codex      only these harnesses (`dth agents` lists all 55);  ALL=1 = every known harness
#   make update                download the latest data (incremental)
#   make snapshot              pack the lake into snapshot/ (gzip chunks < 90 MB + checksums) to commit; make install unpacks it
#   make restore               unpack snapshot/ into the lake; goes on after a stop (FORCE=1 to replace other data; tables you added stay)
#   make uninstall             remove skills, plugins, the data lake and the command
#   make up                    web dashboard + CLI in Docker on http://localhost:9876, this computer only (reads the lake in ~/.lazyquant/dth; DTH_HOST=0.0.0.0 opens it to the network);  make down
#   make up-traefik            the same behind Traefik on http://dth.equitysi.local (compose.traefik.yaml; needs the external docker network `traefik-network`);  make down-traefik
#                              override: DTH_TRAEFIK_HOST=dth.example.local make up-traefik   (also DTH_TRAEFIK_NETWORK, DTH_TRAEFIK_ENTRYPOINT)
#   make web                   dashboard from source = `dth web` (needs node >= 22): http://localhost:9876;  DTH_PORT / DTH_HOST change it
#   make web-dev               the same with the Next.js dev server (hot reload)
#   make tui                   terminal UI (dth tui)
#   make daemon                start the warm CLI daemon (dth daemon start; it also starts itself after the first read command, DTH_NO_DAEMON=1 turns it off)
#   make status | test | validate | generate
#
# Nothing to configure: data lives in ~/.lazyquant/dth. Environment variables exist only for data sources that need an
# account (DTH_FRED_API_KEY, optional) - see skills/<data-skill>/references/sources.md - and for `dth web` (DTH_HOST, DTH_PORT).
SHELL := /bin/bash
BIN   := $(shell uv tool dir --bin 2>/dev/null || echo $(HOME)/.local/bin)
DTH   := $(BIN)/dth
FLAGS := $(if $(ALL),--all,$(if $(AGENT),--agent $(AGENT),--detected)) $(if $(SKIP_DATA),--no-data) $(if $(NO_PLUGIN),--no-plugin) $(if $(DRY_RUN),--dry-run)

.PHONY: install uninstall update status test validate generate agents up down up-traefik down-traefik daemon web web-dev tui snapshot restore

install:
	@command -v uv >/dev/null || { echo "uv is required: https://docs.astral.sh/uv/"; exit 1; }
	@if uv tool list 2>/dev/null | grep -q '^data-harness '; then uv tool uninstall data-harness; fi   # the name of earlier versions: it owned the dh command
	uv tool install --force --editable .
	$(DTH) skills generate >/dev/null
	$(DTH) install $(FLAGS)
	@echo; echo "installed. Try:  dth doctor   |   /dth:dth in your agent   |   dth find 'brent crude'"
	@case ":$$PATH:" in *":$(BIN):"*) ;; *) echo "note: add $(BIN) to PATH to use the dth command";; esac

uninstall:
	@if [ -x "$(DTH)" ]; then $(DTH) uninstall --yes; else uv run dth uninstall --yes; fi

update:
	$(DTH) update

snapshot:
	@if [ -x "$(DTH)" ]; then $(DTH) snapshot; else uv run dth snapshot; fi

restore:
	@if [ -x "$(DTH)" ]; then $(DTH) restore $(if $(FORCE),--force); else uv run dth restore $(if $(FORCE),--force); fi

status:
	$(DTH) doctor

validate:
	$(DTH) validate

generate:
	$(DTH) skills generate

agents:
	$(DTH) agents

test:
	uv run pytest -q

# The container runs as you and mounts the lake and the folder of the register, which are made here: Docker would make them as root. The lake of an earlier version is mounted only when it is there.
export UID ?= $(shell id -u)
export GID ?= $(shell id -g)
export DTH_OLD_LAKE := $(wildcard $(HOME)/.cache/equitysi-dh)

FOLDERS := mkdir -p "$(HOME)/.lazyquant/dth" && mkdir -p -m 700 "$(HOME)/.lazyquant/db"

up:
	@$(FOLDERS)
	docker compose up -d --build --remove-orphans
	@echo; echo "dashboard: http://localhost:$${DTH_PORT:-$${DH_PORT:-9876}}   |   CLI inside: docker compose exec dth dth watch"

down:
	docker compose down

TRAEFIK := docker compose -f docker-compose.yml -f compose.traefik.yaml

up-traefik:
	@n=$${DTH_TRAEFIK_NETWORK:-$${DH_TRAEFIK_NETWORK:-traefik-network}}; docker network inspect "$$n" >/dev/null 2>&1 || { echo "docker network '$$n' not found: start Traefik on it first (docker network create $$n)"; exit 1; }
	@$(FOLDERS)
	$(TRAEFIK) up -d --build --remove-orphans
	@echo; echo "dashboard: http://$${DTH_TRAEFIK_HOST:-$${DH_TRAEFIK_HOST:-dth.equitysi.local}}   (127.0.0.1 $${DTH_TRAEFIK_HOST:-$${DH_TRAEFIK_HOST:-dth.equitysi.local}} in /etc/hosts)   |   also http://localhost:$${DTH_PORT:-$${DH_PORT:-9876}}"

down-traefik:
	$(TRAEFIK) down

daemon:
	@if [ -x "$(DTH)" ]; then $(DTH) daemon start; else uv run dth daemon start; fi

web:
	uv run dth web

web-dev:
	uv run dth web --dev

tui:
	uv run dth tui
