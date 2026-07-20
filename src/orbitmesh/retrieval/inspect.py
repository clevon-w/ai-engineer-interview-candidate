"""Developer inspection command for live retrieval results."""

from __future__ import annotations

import argparse
import os
import sys

from orbitmesh.ingestion.models import IngestionError
from orbitmesh.ingestion.store import QdrantStore
from orbitmesh.retrieval import RetrievalError, RetrievalRequest, RetrievalResult, Retriever


def render_results(results: tuple[RetrievalResult, ...]) -> str:
    lines: list[str] = []
    for rank, result in enumerate(results, start=1):
        models = ",".join(result.models) if result.models else "neutral"
        preview = " ".join(result.text.split())
        if len(preview) > 140:
            preview = preview[:137].rstrip() + "..."
        lines.append(
            f"{rank}. score={result.score:.4f} vector={result.vector_score:.4f} "
            f"source={result.source_id} title={result.title} locator={result.locator} "
            f"models={models} status={result.status}"
        )
        lines.append(f"   preview={preview}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Inspect OrbitMesh retrieval results")
    parser.add_argument("--query", required=True)
    parser.add_argument("--product-line", choices=("home", "pro"))
    parser.add_argument("--model")
    parser.add_argument("--firmware-version")
    parser.add_argument("--backhaul", choices=("wireless", "ethernet"))
    parser.add_argument("--led-color")
    parser.add_argument("--led-motion")
    parser.add_argument("--include-archived", action="store_true")
    parser.add_argument("--limit", type=int, default=5)
    return parser


def main(arguments: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(arguments)
    store = QdrantStore(
        base_url=os.environ.get("ORBITMESH_QDRANT_URL", "http://127.0.0.1:6333"),
        collection_name=os.environ.get(
            "ORBITMESH_QDRANT_COLLECTION", "orbitmesh_corpus"
        ),
    )
    try:
        request = RetrievalRequest(
            query=args.query,
            product_line=args.product_line,
            model=args.model,
            firmware_version=args.firmware_version,
            backhaul=args.backhaul,
            led_color=args.led_color,
            led_motion=args.led_motion,
            include_archived=args.include_archived,
            limit=args.limit,
        )
        results = Retriever(store).retrieve(request)
    except (ValueError, RetrievalError, IngestionError) as error:
        print(f"retrieval failed: {error}", file=sys.stderr)
        return 1
    print(render_results(results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
