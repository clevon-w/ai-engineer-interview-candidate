"""Typed records shared across the ingestion pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class IngestionError(RuntimeError):
    """Concise failure raised by validation, preprocessing, or storage."""


@dataclass(frozen=True)
class SourceRecord:
    source_id: str
    title: str
    path: str
    format: str
    version: str
    effective_date: str


@dataclass(frozen=True)
class MarkdownSection:
    heading_path: tuple[str, ...]
    blocks: tuple[str, ...]


@dataclass(frozen=True)
class SourceMetadata:
    source_id: str
    title: str
    version: str
    effective_date: str
    source_path: str
    product_line: str
    models: tuple[str, ...]
    archived: bool
    status: str


@dataclass(frozen=True)
class Chunk:
    point_id: str
    text: str
    heading_path: tuple[str, ...]
    locator: str
    order: int
    digest: str
    metadata: SourceMetadata


@dataclass(frozen=True)
class VectorPoint:
    point_id: str
    vector: tuple[float, ...]
    payload: dict[str, object]


@dataclass(frozen=True)
class PreparedCorpus:
    document_count: int
    chunk_count: int
    points_by_source: dict[str, tuple[VectorPoint, ...]]


@dataclass(frozen=True)
class StoreSyncResult:
    removed_sources: int
    final_points: int


@dataclass(frozen=True)
class IngestionSummary:
    document_count: int
    chunk_count: int
    removed_sources: int
    collection: str
    final_points: int


class VectorStore(Protocol):
    collection_name: str

    def sync(
        self, points_by_source: dict[str, tuple[VectorPoint, ...]]
    ) -> StoreSyncResult:
        """Replace the collection contents source by source."""
        ...
