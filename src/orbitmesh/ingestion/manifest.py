"""Fail-closed loading of corpus manifests and source paths."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from orbitmesh.ingestion.models import IngestionError, SourceRecord


REQUIRED_FIELDS = ("id", "title", "path", "format", "version", "effective_date")


def load_manifest(
    corpus_root: Path, manifest_path: str | Path = "manifest.json"
) -> tuple[SourceRecord, ...]:
    """Validate a manifest and all referenced files before returning sources."""
    root = Path(corpus_root).resolve()
    relative_manifest = Path(manifest_path)
    if relative_manifest.is_absolute() or ".." in relative_manifest.parts:
        raise IngestionError("manifest path must be relative to the corpus root")
    manifest_file = root / relative_manifest
    try:
        raw = json.loads(manifest_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise IngestionError(
            f"manifest contains invalid JSON at line {error.lineno}"
        ) from None
    except OSError:
        raise IngestionError("manifest could not be read") from None

    if not isinstance(raw, dict):
        raise IngestionError("manifest top level must be an object")
    documents = raw.get("documents")
    if not isinstance(documents, list) or not documents:
        raise IngestionError("manifest documents must be a non-empty list")

    sources: list[SourceRecord] = []
    source_ids: set[str] = set()
    normalized_paths: set[str] = set()
    for index, document in enumerate(documents, start=1):
        label = f"document {index}"
        if not isinstance(document, dict):
            raise IngestionError(f"{label} must be an object")
        values: dict[str, str] = {}
        for field in REQUIRED_FIELDS:
            value = document.get(field)
            if not isinstance(value, str) or not value.strip():
                raise IngestionError(f"{label} field {field} must be a non-empty string")
            values[field] = value.strip()
        label = f"source {values['id']}"
        if values["format"].lower() != "markdown":
            raise IngestionError(f"{label} format must be markdown")
        try:
            parsed_date = date.fromisoformat(values["effective_date"])
        except ValueError:
            raise IngestionError(f"{label} effective_date must be ISO YYYY-MM-DD") from None
        if parsed_date.isoformat() != values["effective_date"]:
            raise IngestionError(f"{label} effective_date must be ISO YYYY-MM-DD")

        raw_path = Path(values["path"])
        if raw_path.is_absolute():
            raise IngestionError(f"{label} path must be relative")
        if ".." in raw_path.parts:
            raise IngestionError(f"{label} path contains traversal")
        normalized = raw_path.as_posix()
        candidate = (root / raw_path).resolve(strict=False)
        try:
            candidate.relative_to(root)
        except ValueError:
            raise IngestionError(f"{label} path escapes corpus root") from None
        if candidate.suffix.lower() != ".md":
            raise IngestionError(f"{label} path must identify a .md file")
        if not candidate.exists():
            raise IngestionError(f"{label} file does not exist")
        if not candidate.is_file():
            raise IngestionError(f"{label} path must identify a regular file")
        if values["id"] in source_ids:
            raise IngestionError(f"duplicate source id: {values['id']}")
        if normalized in normalized_paths:
            raise IngestionError(f"duplicate source path: {normalized}")
        source_ids.add(values["id"])
        normalized_paths.add(normalized)
        sources.append(
            SourceRecord(
                source_id=values["id"],
                title=values["title"],
                path=normalized,
                format="markdown",
                version=values["version"],
                effective_date=values["effective_date"],
            )
        )
    return tuple(sources)
