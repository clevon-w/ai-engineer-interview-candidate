PYTHON ?= python3
VENV ?= .venv
VENV_PYTHON := $(VENV)/bin/python

.PHONY: setup chat ingest test

setup:
	$(PYTHON) -m venv $(VENV)
	$(VENV_PYTHON) -m pip install --disable-pip-version-check --no-index --no-deps --no-build-isolation --force-reinstall .
	$(VENV_PYTHON) -c "import orbitmesh"

chat: setup
	./scripts/chat.sh

ingest: setup
	@$(VENV_PYTHON) -c "import os, urllib.request; base = os.environ.get('ORBITMESH_QDRANT_URL', 'http://127.0.0.1:6333').rstrip('/'); urllib.request.urlopen(base + '/healthz', timeout=2).read()" 2>/dev/null || docker compose -p orbitmesh up -d --wait qdrant
	./scripts/ingest.sh

test: setup
	$(VENV_PYTHON) -m unittest discover -s tests -p 'test_*.py' -v
