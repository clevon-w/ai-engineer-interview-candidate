PYTHON ?= python3
VENV ?= .venv
VENV_PYTHON := $(VENV)/bin/python

.PHONY: setup chat test

setup:
	$(PYTHON) -m venv $(VENV)
	$(VENV_PYTHON) -m pip install --disable-pip-version-check --no-index --no-deps --no-build-isolation --force-reinstall .
	$(VENV_PYTHON) -c "import orbitmesh"

chat: setup
	./scripts/chat.sh

test: setup
	$(VENV_PYTHON) -m unittest discover -s tests -p 'test_*.py' -v
