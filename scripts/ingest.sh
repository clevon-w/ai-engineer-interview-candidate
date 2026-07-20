#!/bin/sh
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
REPOSITORY_ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)
PYTHON="$REPOSITORY_ROOT/.venv/bin/python"

if [ ! -x "$PYTHON" ]; then
    echo "OrbitMesh environment is missing; run 'make setup' first." >&2
    exit 1
fi

exec "$PYTHON" -m orbitmesh.ingestion "$REPOSITORY_ROOT/corpus/manifest.json"
