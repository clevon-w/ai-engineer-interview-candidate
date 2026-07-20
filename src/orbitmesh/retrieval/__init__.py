"""Context-aware retrieval over the ingested OrbitMesh corpus."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Callable, Protocol

from orbitmesh.ingestion.embedding import embed_text
from orbitmesh.ingestion.store import QdrantSearchResult


class RetrievalError(RuntimeError):
    """Raised when retrieval input or indexed payloads cannot be used safely."""


class SearchStore(Protocol):
    def search(
        self, vector: tuple[float, ...], limit: int
    ) -> tuple[QdrantSearchResult, ...]:
        """Return vector-search candidates with full payloads."""
        ...


PRODUCT_LINES = {"home", "pro"}
BACKHAULS = {"wireless", "ethernet"}
LED_MOTIONS = {"solid", "flashing", "pulsing", "off", "unlit"}
MAX_LIMIT = 10
MODEL_PRODUCT = {
    "n1": "home",
    "r1": "home",
    "n5 pro": "pro",
    "r5 pro": "pro",
}
VERSION_RE = re.compile(r"\b\d+\.\d+(?:\.\d+)?\b")

# Whole-word terms only: substring matching would let "wirelessly" (a wired
# backhaul precondition, e.g. "pair wirelessly before connecting Ethernet")
# falsely count as wireless-backhaul evidence, and would let negated prose
# such as "do not move a wired N1 closer" falsely count as wireless-placement
# evidence via a bare "closer" substring.
ETHERNET_TERMS = ("ethernet", "wired", "lan port", "switch")
WIRELESS_TERMS = ("wireless", "wi-fi", "placement", "mesh link", "mesh signal")
_WORD_BOUNDARY_CACHE: dict[str, re.Pattern[str]] = {}


def _contains_word(text: str, terms: tuple[str, ...]) -> bool:
    """Whole-word containment, cheaper than a fresh regex compile per call."""
    for term in terms:
        pattern = _WORD_BOUNDARY_CACHE.get(term)
        if pattern is None:
            pattern = re.compile(r"\b" + re.escape(term) + r"\b")
            _WORD_BOUNDARY_CACHE[term] = pattern
        if pattern.search(text):
            return True
    return False


def _is_safety_section(result: "RetrievalResult") -> bool:
    """A chunk is the safety section only if its own subheading says so.

    Checking the whole indexed text (as opposed to just the section's own
    subheading) is unreliable here: every chunk from `warranty-safety-policy`
    shares the document title "OrbitMesh Warranty, Safety, and Escalation
    Policy", so a substring check anywhere in that text would flag every
    section in the document (e.g. "Limited warranty") as the safety
    section, letting unrelated warranty/escalation prose outrank the actual
    safety guidance. `heading_path` must therefore hold at least one
    subheading beyond the document title (length > 1) so the document's own
    title-only front-matter chunk -- whose sole heading segment is that same
    title, itself containing the word "Safety" -- is not misclassified too.
    """
    if len(result.heading_path) <= 1:
        return False
    return _contains_word(result.heading_path[-1].casefold(), ("safety",))


def _backhaul_signals(result: "RetrievalResult") -> tuple[bool, bool]:
    """Return (has_ethernet, has_wireless) evidence for one indexed chunk.

    The curated section subheading is an authoritative signal: a subheading
    that exclusively names one backhaul (e.g. "Wired backhaul", "Wireless
    N1") takes precedence over an incidental mention of the other backhaul
    inside the body prose (e.g. "Wired and wireless nodes may coexist", or a
    pairing precondition such as "pair wirelessly before connecting
    Ethernet"). Only genuine subheadings are consulted -- as with
    `_is_safety_section`, the document title itself (`heading_path[0]`) is
    excluded so a title that happened to name a backhaul could not
    misclassify every chunk in that document. A heading with no exclusive
    signal, or with both/neither term, falls back to the whole indexed text.
    """
    heading_text = " ".join(result.heading_path[1:]).casefold()
    heading_ethernet = _contains_word(heading_text, ETHERNET_TERMS)
    heading_wireless = _contains_word(heading_text, WIRELESS_TERMS)
    if heading_ethernet and not heading_wireless:
        return True, False
    if heading_wireless and not heading_ethernet:
        return False, True
    body_text = _search_blob(result)
    return _contains_word(body_text, ETHERNET_TERMS), _contains_word(body_text, WIRELESS_TERMS)


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = " ".join(value.strip().split())
    return normalized or None


@dataclass(frozen=True)
class RetrievalRequest:
    query: str
    product_line: str | None = None
    model: str | None = None
    firmware_version: str | None = None
    backhaul: str | None = None
    led_color: str | None = None
    led_motion: str | None = None
    include_archived: bool = False
    limit: int = 5

    def __post_init__(self) -> None:
        query = _clean(self.query)
        if query is None:
            raise ValueError("query must not be empty")
        product_line = _clean(self.product_line)
        if product_line is not None:
            product_line = product_line.casefold()
            if product_line not in PRODUCT_LINES:
                raise ValueError("product_line must be home or pro")
        model = _clean(self.model)
        model_key = model.casefold() if model else None
        inferred_product = MODEL_PRODUCT.get(model_key or "")
        if product_line is None:
            product_line = inferred_product
        elif inferred_product is not None and product_line != inferred_product:
            raise RetrievalError("model and product_line context are contradictory")

        backhaul = _clean(self.backhaul)
        if backhaul is not None:
            backhaul = backhaul.casefold()
            if backhaul not in BACKHAULS:
                raise ValueError("backhaul must be wireless or ethernet")

        led_motion = _clean(self.led_motion)
        if led_motion is not None:
            led_motion = led_motion.casefold()
            if led_motion not in LED_MOTIONS:
                raise ValueError("led_motion is unsupported")

        if isinstance(self.limit, bool) or not isinstance(self.limit, int) or not 1 <= self.limit <= MAX_LIMIT:
            raise ValueError(f"limit must be an integer from 1 to {MAX_LIMIT}")

        object.__setattr__(self, "query", query)
        object.__setattr__(self, "product_line", product_line)
        object.__setattr__(self, "model", model)
        object.__setattr__(self, "firmware_version", _clean(self.firmware_version))
        object.__setattr__(self, "backhaul", backhaul)
        object.__setattr__(self, "led_color", _clean(self.led_color).casefold() if _clean(self.led_color) else None)
        object.__setattr__(self, "led_motion", led_motion)

    def enriched_query(self) -> str:
        parts = [self.query]
        if self.product_line:
            parts.append(f"product: {self.product_line}")
        if self.model:
            parts.append(f"model: {self.model}")
        if self.firmware_version:
            parts.append(f"firmware: {self.firmware_version}")
        if self.backhaul:
            parts.append(f"backhaul: {self.backhaul}")
        if self.led_color or self.led_motion:
            parts.append(f"LED: {' '.join(part for part in (self.led_motion, self.led_color) if part)}")
        return "\n".join(parts)


@dataclass(frozen=True)
class RetrievalResult:
    chunk_id: str
    source_id: str
    title: str
    locator: str
    heading_path: tuple[str, ...]
    text: str
    score: float
    vector_score: float
    version: str
    effective_date: str
    product_line: str
    models: tuple[str, ...]
    archived: bool
    status: str
    applicability: tuple[str, ...]


class Retriever:
    def __init__(
        self,
        store: SearchStore,
        embedder: Callable[[str], tuple[float, ...]] = embed_text,
    ) -> None:
        self.store = store
        self.embedder = embedder

    def retrieve(self, request: RetrievalRequest) -> tuple[RetrievalResult, ...]:
        vector = self.embedder(request.enriched_query())
        candidate_limit = max(20, request.limit * 4)
        candidates = self.store.search(vector, candidate_limit)
        results = [
            result
            for candidate in candidates
            for result in [self._candidate_result(candidate, request)]
            if result is not None
        ]
        results.sort(
            key=lambda result: (
                -result.score,
                -result.vector_score,
                result.source_id,
                result.locator,
                result.chunk_id,
            )
        )
        return tuple(results[: request.limit])

    def _candidate_result(
        self, candidate: QdrantSearchResult, request: RetrievalRequest
    ) -> RetrievalResult | None:
        result = _payload_to_result(candidate)
        text = _search_blob(result)
        applicability: list[str] = []
        adjustment = 0.0

        product = result.product_line.casefold()
        if request.product_line and product not in (request.product_line, "both"):
            return None
        if request.product_line and product == request.product_line:
            adjustment += 0.30
            applicability.append(f"product:{request.product_line}")
        elif product == "both":
            adjustment += 0.05
            applicability.append("product:neutral")

        if request.model:
            requested_model = request.model.casefold()
            indexed_models = {model.casefold() for model in result.models}
            if indexed_models and requested_model not in indexed_models:
                return None
            model_blob = " ".join((result.locator, result.text)).casefold()
            conflicting_models = {
                "n1": ("r1", "n5 pro", "r5 pro"),
                "r1": ("n1", "n5 pro", "r5 pro"),
                "n5 pro": ("n1", "r1", "r5 pro"),
                "r5 pro": ("n1", "r1", "n5 pro"),
            }
            if requested_model not in model_blob and _contains_any(
                model_blob, conflicting_models.get(requested_model, ())
            ):
                adjustment -= 0.45
            if requested_model in indexed_models:
                adjustment += 0.40
                applicability.append(f"model:{request.model}")
            if requested_model in model_blob:
                adjustment += 0.50
                applicability.append("model:exact-text")
            elif not indexed_models:
                applicability.append("model:neutral")

        if request.backhaul:
            has_ethernet, has_wireless = _backhaul_signals(result)
            ethernet_only = has_ethernet and not has_wireless
            wireless_only = has_wireless and not has_ethernet
            if request.backhaul == "ethernet" and wireless_only:
                return None
            if request.backhaul == "wireless" and ethernet_only:
                return None
            if request.backhaul == "ethernet" and has_ethernet:
                adjustment += 0.35
                applicability.append("backhaul:ethernet")
                if has_wireless:
                    # Mixed-signal chunk: still eligible, but a clean
                    # ethernet-only chunk should outrank one that also
                    # discusses wireless backhaul.
                    adjustment -= 0.10
            elif request.backhaul == "wireless" and has_wireless:
                adjustment += 0.35
                applicability.append("backhaul:wireless")
                if has_ethernet:
                    adjustment -= 0.10

        if request.firmware_version:
            versions = set(VERSION_RE.findall(text))
            if versions and request.firmware_version not in versions:
                return None
            if request.firmware_version in versions:
                adjustment += 0.45
                applicability.append(f"firmware:{request.firmware_version}")
            if request.firmware_version in result.locator:
                adjustment += 0.45
                applicability.append("firmware:locator")

        if request.include_archived:
            if result.archived:
                adjustment += 0.45
                applicability.append("archive:requested")
            else:
                adjustment += 0.05
                applicability.append("archive:current")
        elif result.archived:
            adjustment -= 0.45
            applicability.append("archive:penalized")
        else:
            adjustment += 0.20
            applicability.append("archive:current")

        if request.led_color and request.led_color in text:
            adjustment += 0.15
            applicability.append(f"led-color:{request.led_color}")
        if request.led_motion and request.led_motion in text:
            adjustment += 0.15
            applicability.append(f"led-motion:{request.led_motion}")
        if request.led_color and request.led_motion and f"{request.led_motion} {request.led_color}" in text:
            adjustment += 0.30
            applicability.append("led:exact")

        query = request.query.casefold()
        if _contains_any(query, ("burning", "overheating", "hot", "liquid", "smell", "smoke")):
            if result.source_id == "warranty-safety-policy" and _is_safety_section(result):
                adjustment += 1.0
                applicability.append("intent:safety")
            elif _contains_any(text, ("slow", "setup", "pair", "placement")):
                adjustment -= 0.20

        if "factory reset" in query:
            if result.source_id == "reset-recovery-guide" and "factory reset" in text:
                adjustment += 0.80
                applicability.append("intent:factory-reset")

        if "current firmware" in query and result.source_id == "firmware-release-notes":
            adjustment += 0.70
            applicability.append("intent:current-firmware")
        if "archived" in query and result.archived:
            adjustment += 0.60
            applicability.append("intent:archived")

        score = result.vector_score + adjustment
        if not math.isfinite(score):
            raise RetrievalError("computed retrieval score is not finite")
        return RetrievalResult(
            chunk_id=result.chunk_id,
            source_id=result.source_id,
            title=result.title,
            locator=result.locator,
            heading_path=result.heading_path,
            text=result.text,
            score=score,
            vector_score=result.vector_score,
            version=result.version,
            effective_date=result.effective_date,
            product_line=result.product_line,
            models=result.models,
            archived=result.archived,
            status=result.status,
            applicability=tuple(applicability),
        )


def _payload_to_result(candidate: QdrantSearchResult) -> RetrievalResult:
    payload = candidate.payload
    try:
        text = _required_str(payload, "text")
        source_id = _required_str(payload, "source_id")
        title = _required_str(payload, "title")
        version = _required_str(payload, "version")
        effective_date = _required_str(payload, "effective_date")
        product_line = _required_str(payload, "product_line").casefold()
        locator = _required_str(payload, "locator")
        status = _required_str(payload, "status")
        heading_path_raw = payload["heading_path"]
        models_raw = payload["models"]
        archived = payload["archived"]
    except KeyError as error:
        raise RetrievalError(f"indexed payload missing {error.args[0]}") from None
    if product_line not in {"home", "pro", "both"}:
        raise RetrievalError("indexed payload has unsupported product_line")
    if not isinstance(heading_path_raw, list) or not all(
        isinstance(item, str) and item for item in heading_path_raw
    ):
        raise RetrievalError("indexed payload heading_path is invalid")
    if not isinstance(models_raw, list) or not all(
        isinstance(item, str) and item for item in models_raw
    ):
        raise RetrievalError("indexed payload models is invalid")
    if not isinstance(archived, bool):
        raise RetrievalError("indexed payload archived is invalid")
    return RetrievalResult(
        chunk_id=candidate.point_id,
        source_id=source_id,
        title=title,
        locator=locator,
        heading_path=tuple(heading_path_raw),
        text=text,
        score=candidate.score,
        vector_score=candidate.score,
        version=version,
        effective_date=effective_date,
        product_line=product_line,
        models=tuple(models_raw),
        archived=archived,
        status=status,
        applicability=(),
    )


def _required_str(payload: dict[str, object], key: str) -> str:
    value = payload[key]
    if not isinstance(value, str) or not value:
        raise RetrievalError(f"indexed payload {key} is invalid")
    return value


def _search_blob(result: RetrievalResult) -> str:
    return " ".join(
        (
            result.text,
            result.source_id,
            result.title,
            result.locator,
            " ".join(result.heading_path),
            " ".join(result.models),
        )
    ).casefold()


def _contains_any(text: str, terms: tuple[str, ...]) -> bool:
    return any(term in text for term in terms)
