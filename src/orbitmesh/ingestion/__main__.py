"""Installed command-line entry point for live Qdrant ingestion."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from orbitmesh.ingestion.models import IngestionError
from orbitmesh.ingestion.pipeline import ingest_manifest
from orbitmesh.ingestion.store import QdrantStore


def main(arguments: list[str] | None = None) -> int:
    args = sys.argv[1:] if arguments is None else arguments
    if len(args) != 1:
        print("usage: python -m orbitmesh.ingestion MANIFEST", file=sys.stderr)
        return 2
    store = QdrantStore(
        base_url=os.environ.get("ORBITMESH_QDRANT_URL", "http://127.0.0.1:6333"),
        collection_name=os.environ.get(
            "ORBITMESH_QDRANT_COLLECTION", "orbitmesh_corpus"
        ),
    )
    try:
        summary = ingest_manifest(Path(args[0]), store)
    except IngestionError as error:
        print(f"ingestion failed: {error}", file=sys.stderr)
        return 1
    print(
        f"documents={summary.document_count} chunks={summary.chunk_count} "
        f"removed_sources={summary.removed_sources} collection={summary.collection} "
        f"final_points={summary.final_points}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
