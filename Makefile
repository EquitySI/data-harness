# data-harness: install the `dh` command + skills into every agent harness + the data lake in ~/.cache/equitysi-dh
#
#   make install               command (uv tool), skills in every detected harness (Claude Code, Codex, omp, Hermes, OpenCode, ...), data download
#   make install SKIP_DATA=1   everything except the (hours-long) data download; fetch later with `dh update`
#   make install AGENT=claude,codex      only these harnesses (`dh agents` lists all 55);  ALL=1 = every known harness
#   make update                download the latest data (incremental)
#   make uninstall             remove skills, plugins, the data lake and the command
#   make status | test | validate | generate
#
# Nothing to configure: data lives in ~/.cache/equitysi-dh. Environment variables exist only for data sources that need an
# account (DH_FRED_API_KEY, optional) - see skills/<data-skill>/references/sources.md.
SHELL := /bin/bash
BIN   := $(shell uv tool dir --bin 2>/dev/null || echo $(HOME)/.local/bin)
DH    := $(BIN)/dh
FLAGS := $(if $(ALL),--all,$(if $(AGENT),--agent $(AGENT),--detected)) $(if $(SKIP_DATA),--no-data) $(if $(NO_PLUGIN),--no-plugin) $(if $(DRY_RUN),--dry-run)

.PHONY: install uninstall update status test validate generate agents

install:
	@command -v uv >/dev/null || { echo "uv is required: https://docs.astral.sh/uv/"; exit 1; }
	uv tool install --force --editable .
	$(DH) skills generate >/dev/null
	$(DH) install $(FLAGS)
	@echo; echo "installed. Try:  dh doctor   |   /dh in your agent   |   dh find 'brent crude'"
	@case ":$$PATH:" in *":$(BIN):"*) ;; *) echo "note: add $(BIN) to PATH to use the dh command";; esac

uninstall:
	@if [ -x "$(DH)" ]; then $(DH) uninstall --yes; else uv run dh uninstall --yes; fi

update:
	$(DH) update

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
