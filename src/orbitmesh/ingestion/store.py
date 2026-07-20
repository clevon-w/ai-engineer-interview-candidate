"""Small standard-library Qdrant HTTP synchronization client."""

from __future__ import annotations

import json
import math
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Callable

from orbitmesh.ingestion.embedding import DIMENSIONS
from orbitmesh.ingestion.models import (
    IngestionError,
    StoreSyncResult,
    VectorPoint,
)


Requester = Callable[[str, str, object], object]
COLLECTION_NAME = re.compile(r"^[A-Za-z0-9_-]+$")


@dataclass(frozen=True)
class QdrantSearchResult:
    point_id: str
    score: float
    payload: dict[str, object]


class QdrantStore:
    """Synchronize deterministic point sets with one Qdrant collection."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:6333",
        collection_name: str = "orbitmesh_corpus",
        timeout: float = 10.0,
        requester: Requester | None = None,
    ) -> None:
        if not COLLECTION_NAME.fullmatch(collection_name):
            raise IngestionError("Qdrant collection name contains unsupported characters")
        if not base_url.startswith(("http://", "https://")):
            raise IngestionError("Qdrant URL must use http or https")
        self.base_url = base_url.rstrip("/")
        self.collection_name = collection_name
        self.timeout = timeout
        self._requester = requester

    @property
    def _collection_path(self) -> str:
        return f"/collections/{self.collection_name}"

    def ensure_collection(self) -> None:
        response = self._request("GET", self._collection_path, None)
        if response is None:
            self._request(
                "PUT",
                self._collection_path,
                {"vectors": {"size": DIMENSIONS, "distance": "Cosine"}},
            )
            return
        try:
            vectors = response["result"]["config"]["params"]["vectors"]
            size = vectors["size"]
            distance = vectors["distance"]
        except (KeyError, TypeError):
            raise IngestionError("Qdrant collection response has invalid vector configuration") from None
        if size != DIMENSIONS or str(distance).lower() != "cosine":
            raise IngestionError(
                "Qdrant collection has incompatible vector configuration; "
                f"expected size {DIMENSIONS} and Cosine distance"
            )

    def sync(
        self, points_by_source: dict[str, tuple[VectorPoint, ...]]
    ) -> StoreSyncResult:
        self.ensure_collection()
        existing_sources = self._source_ids()
        current_sources = set(points_by_source)

        for source_id in sorted(current_sources):
            self._delete_source(source_id)
            points = points_by_source[source_id]
            for start in range(0, len(points), 64):
                batch = points[start : start + 64]
                self._upsert(batch)
        removed = existing_sources - current_sources
        for source_id in sorted(removed):
            self._delete_source(source_id)
        return StoreSyncResult(
            removed_sources=len(removed),
            final_points=sum(len(points) for points in points_by_source.values()),
        )

    def search(
        self, vector: tuple[float, ...], limit: int
    ) -> tuple[QdrantSearchResult, ...]:
        """Read matching points with payloads from the existing collection."""
        if (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or limit < 1
        ):
            raise IngestionError("Qdrant search limit must be a positive integer")
        if len(vector) != DIMENSIONS or any(not math.isfinite(value) for value in vector):
            raise IngestionError(f"Qdrant search vector must have {DIMENSIONS} finite values")

        response = self._request("GET", self._collection_path, None)
        if response is None:
            raise IngestionError("Qdrant collection is absent; run make ingest first")
        try:
            points_count = response["result"]["points_count"]
        except (KeyError, TypeError):
            raise IngestionError("Qdrant collection response has invalid point count") from None
        if not isinstance(points_count, int) or points_count < 1:
            raise IngestionError("Qdrant collection is empty; run make ingest first")

        response = self._request(
            "POST",
            f"{self._collection_path}/points/search",
            {
                "vector": list(vector),
                "limit": limit,
                "with_payload": True,
                "with_vector": False,
            },
        )
        try:
            raw_results = response["result"]
        except (KeyError, TypeError):
            raise IngestionError("Qdrant search response is invalid") from None
        if not isinstance(raw_results, list):
            raise IngestionError("Qdrant search response is invalid")

        results: list[QdrantSearchResult] = []
        for item in raw_results:
            if not isinstance(item, dict):
                raise IngestionError("Qdrant search response is invalid")
            point_id = item.get("id")
            score = item.get("score")
            payload = item.get("payload")
            if (
                not isinstance(point_id, str)
                or isinstance(score, bool)
                or not isinstance(score, (int, float))
                or not math.isfinite(float(score))
                or not isinstance(payload, dict)
            ):
                raise IngestionError("Qdrant search response is invalid")
            results.append(
                QdrantSearchResult(
                    point_id=point_id,
                    score=float(score),
                    payload=dict(payload),
                )
            )
        return tuple(results)

    def _source_ids(self) -> set[str]:
        source_ids: set[str] = set()
        offset: object = None
        seen_offsets: set[str] = set()
        while True:
            payload: dict[str, object] = {
                "limit": 256,
                "with_payload": ["source_id"],
                "with_vector": False,
            }
            if offset is not None:
                payload["offset"] = offset
            response = self._request(
                "POST", f"{self._collection_path}/points/scroll", payload
            )
            try:
                result = response["result"]
                points = result["points"]
                next_offset = result.get("next_page_offset")
            except (KeyError, TypeError):
                raise IngestionError("Qdrant scroll response is invalid") from None
            if not isinstance(points, list):
                raise IngestionError("Qdrant scroll response points must be a list")
            for point in points:
                try:
                    source_id = point["payload"]["source_id"]
                except (KeyError, TypeError):
                    continue
                if isinstance(source_id, str) and source_id:
                    source_ids.add(source_id)
            if next_offset is None:
                return source_ids
            marker = json.dumps(next_offset, sort_keys=True)
            if marker in seen_offsets:
                raise IngestionError("Qdrant scroll returned a repeated offset")
            seen_offsets.add(marker)
            offset = next_offset

    def _delete_source(self, source_id: str) -> None:
        self._request(
            "POST",
            f"{self._collection_path}/points/delete?wait=true",
            {
                "filter": {
                    "must": [
                        {"key": "source_id", "match": {"value": source_id}}
                    ]
                }
            },
        )

    def _upsert(self, points: tuple[VectorPoint, ...]) -> None:
        self._request(
            "PUT",
            f"{self._collection_path}/points?wait=true",
            {
                "points": [
                    {
                        "id": point.point_id,
                        "vector": list(point.vector),
                        "payload": point.payload,
                    }
                    for point in points
                ]
            },
        )

    def _request(self, method: str, path: str, payload: object) -> object:
        if self._requester is not None:
            return self._requester(method, path, payload)
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            self.base_url + path,
            data=body,
            method=method,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8")
        except urllib.error.HTTPError as error:
            if method == "GET" and error.code == 404:
                return None
            raise IngestionError(
                f"Qdrant request failed with HTTP {error.code} for {path}"
            ) from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise IngestionError("could not connect to the local Qdrant service") from None
        try:
            decoded = json.loads(raw)
        except json.JSONDecodeError:
            raise IngestionError(f"Qdrant returned invalid JSON for {path}") from None
        if not isinstance(decoded, dict):
            raise IngestionError(f"Qdrant returned an invalid response for {path}")
        if decoded.get("status") not in (None, "ok"):
            raise IngestionError(f"Qdrant operation failed for {path}")
        return decoded
