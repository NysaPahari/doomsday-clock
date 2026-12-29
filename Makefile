ifeq ($(OS),Windows_NT)
	PYTHON ?= python
	SETUP_PY := .venv/Scripts/python.exe
	VENV_PY := $(if $(wildcard .venv/Scripts/python.exe),.venv/Scripts/python.exe,$(PYTHON))
else
	PYTHON ?= python3
	SETUP_PY := .venv/bin/python
	VENV_PY := $(if $(wildcard .venv/bin/python),.venv/bin/python,$(PYTHON))
endif

SANDBOX_IMAGE ?= doomsday-clock-sandbox
BENCH_MODELS ?= mock:default
BENCH_SAMPLES ?= 1
BENCH_TASKS ?= all
BENCH_FLAGS ?=
REPRODUCE_MODELS ?= gemini-3.5-flash-lite
REPRODUCE_SAMPLES ?= 1
REPRODUCE_TASKS ?= all
REPRODUCE_FLAGS ?= --repair --jobs 1
ABLATE_RAW ?= results/runs/20261226T120913Z/raw.jsonl
ABLATE_MAX_SAMPLES ?= 10

.PHONY: setup check test lint sandbox-build bench reproduce demo ablate judge judge-quick mutate verify-summary

setup:
	"$(PYTHON)" -m venv .venv
	"$(SETUP_PY)" -m pip install --upgrade pip
	"$(SETUP_PY)" -m pip install -e ".[dev]"

lint:
	"$(VENV_PY)" -m ruff check .
	"$(VENV_PY)" -m ruff format --check .

test:
	"$(VENV_PY)" -m pytest

check: lint test

sandbox-build:
	docker build -f Dockerfile.sandbox -t $(SANDBOX_IMAGE) .

bench:
	"$(VENV_PY)" -m expiry bench --models "$(BENCH_MODELS)" --samples $(BENCH_SAMPLES) --tasks "$(BENCH_TASKS)" $(BENCH_FLAGS)

reproduce:
	"$(VENV_PY)" -m expiry bench --models "$(REPRODUCE_MODELS)" --samples $(REPRODUCE_SAMPLES) --tasks "$(REPRODUCE_TASKS)" --mode replay $(REPRODUCE_FLAGS)

demo:
	"$(VENV_PY)" -m expiry serve --mode replay --cache-dir demo_cache

ablate:
	"$(VENV_PY)" -m expiry ablate --raw-jsonl "$(ABLATE_RAW)" --max-samples $(ABLATE_MAX_SAMPLES) --mode replay

judge:
	"$(VENV_PY)" -m expiry judge

judge-quick:
	"$(VENV_PY)" -m expiry judge --quick

mutate:
	"$(VENV_PY)" -m expiry mutate

verify-summary:
	"$(VENV_PY)" -m expiry verify-summary
