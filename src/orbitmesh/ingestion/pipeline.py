"""Fail-closed orchestration from manifest through vector-store sync."""

from __future__ import annotations

from pathlib import Path

from orbitmesh.ingestion.chunking import chunk_source
from orbitmesh.ingestion.embedding import MODEL_ID, embed_text
from orbitmesh.ingestion.manifest import load_manifest
from orbitmesh.ingestion.markdown import parse_markdown
from orbitmesh.ingestion.metadata import enrich_metadata
from orbitmesh.ingestion.models import (
    IngestionError,
    IngestionSummary,
    PreparedCorpus,
    VectorPoint,
    VectorStore,
)


def prepare_corpus(manifest_path: Path) -> PreparedCorpus:
    """Validate and preprocess the complete manifest without mutating a store."""
    manifest = Path(manifest_path)
    corpus_root = manifest.parent
    sources = load_manifest(corpus_root, manifest.name)
    points_by_source: dict[str, tuple[VectorPoint, ...]] = {}
    chunk_count = 0
    for source in sources:
        source_path = corpus_root / source.path
        try:
            text = source_path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            raise IngestionError(f"source {source.source_id} could not be read as UTF-8") from None
        sections = parse_markdown(text, source.title)
        metadata = enrich_metadata(source, text)
        chunks = chunk_source(source, metadata, sections)
        if not chunks:
            raise IngestionError(f"source {source.source_id} produced no content chunks")
        source_points: list[VectorPoint] = []
        for chunk in chunks:
            try:
                vector = embed_text(chunk.text)
            except (ValueError, OverflowError):
                raise IngestionError(f"source {source.source_id} could not be embedded") from None
            payload: dict[str, object] = {
                "text": chunk.text,
                "source_id": metadata.source_id,
                "title": metadata.title,
                "version": metadata.version,
                "effective_date": metadata.effective_date,
                "source_path": metadata.source_path,
                "product_line": metadata.product_line,
                "models": list(metadata.models),
                "archived": metadata.archived,
                "status": metadata.status,
                "heading_path": list(chunk.heading_path),
                "locator": chunk.locator,
                "chunk_order": chunk.order,
                "content_digest": chunk.digest,
                "embedding_model": MODEL_ID,
            }
            source_points.append(VectorPoint(chunk.point_id, vector, payload))
        points_by_source[source.source_id] = tuple(source_points)
        chunk_count += len(source_points)
    return PreparedCorpus(len(sources), chunk_count, points_by_source)


def ingest_manifest(manifest_path: Path, store: VectorStore) -> IngestionSummary:
    """Preprocess everything, then perform one synchronized store mutation."""
    prepared = prepare_corpus(manifest_path)
    result = store.sync(prepared.points_by_source)
    return IngestionSummary(
        document_count=prepared.document_count,
        chunk_count=prepared.chunk_count,
        removed_sources=result.removed_sources,
        collection=store.collection_name,
        final_points=result.final_points,
    )
