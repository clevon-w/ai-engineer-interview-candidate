"""Runtime document-scope metadata derived from manifest and source text."""

from __future__ import annotations

import re

from orbitmesh.ingestion.models import SourceMetadata, SourceRecord


MODEL_TOKEN = re.compile(r"\b([A-Z]\d+(?:\s+Pro)?)\b")
SECOND_LEVEL_HEADING = re.compile(r"(?m)^\s{0,3}##\s+")
NEGATIVE_APPLICABILITY = re.compile(
    r"(?i)\bdo not apply\b[^.\n]*(?:\.|$)"
)


def enrich_metadata(source: SourceRecord, text: str) -> SourceMetadata:
    """Derive scope, explicit models, and document-level archive status."""
    positive_scope_text = NEGATIVE_APPLICABILITY.sub("", text)
    models = tuple(
        sorted(
            {
                match.group(1)
                for match in MODEL_TOKEN.finditer(positive_scope_text)
                if not match.group(1).startswith("E")
            }
        )
    )
    preamble = SECOND_LEVEL_HEADING.split(text, maxsplit=1)[0]
    scope_text = f"{source.title}\n{preamble}".lower()
    standard_models = [model for model in models if not model.endswith(" Pro")]
    pro_models = [model for model in models if model.endswith(" Pro")]

    if "policy" in source.title.lower() and "applies to:" not in scope_text:
        product_line = "both"
    elif standard_models and pro_models:
        product_line = "both"
    elif pro_models or "pro series" in scope_text:
        product_line = "pro"
    elif standard_models or "home" in scope_text:
        product_line = "home"
    else:
        product_line = "both"

    archived = bool(re.search(r"\barchiv(?:e|ed)\b", scope_text))
    return SourceMetadata(
        source_id=source.source_id,
        title=source.title,
        version=source.version,
        effective_date=source.effective_date,
        source_path=source.path,
        product_line=product_line,
        models=models,
        archived=archived,
        status="archived" if archived else "current",
    )
