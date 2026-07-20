"""Turn one policy decision into a cited response using real retrieval.

The LLM's job is narrow: phrase one policy-selected step using retrieved
evidence, and nothing else. It never decides ``action``, never decides
whether a factory reset proceeds (that stays exactly as ``orbitmesh.policy``
and ``orbitmesh.session_state`` left it), and never invents a citation --
``citations`` is always built by this module from the actual top
``RetrievalResult`` the retriever returned for this turn, never parsed out of
the LLM's freeform output (R-06).
"""

from __future__ import annotations

from dataclasses import dataclass

from orbitmesh.llm import LLMClient, LLMMessage
from orbitmesh.policy import PolicyDecision
from orbitmesh.retrieval import RetrievalRequest, RetrievalResult, Retriever

# Reused by `ChatService` when no `ResponseGenerator` is configured (see
# "Integration point" in docs/packets/P6-llm-integration.md) so the
# claim-free fallback wording lives in exactly one place.
FALLBACK_RESPONSE_TEXT = {
    "resolved": "Glad that's resolved. Let us know if anything else comes up.",
    "escalate": "This needs a specialist — I'm escalating this to the OrbitMesh support team.",
    "instruct": "Let's try the next troubleshooting step for your device.",
    "ask": "Could you share a bit more detail about the issue?",
}

# R-16: when retrieval returns no usable evidence for an `instruct` decision,
# fall back to `escalate` with a short, claim-free message rather than
# fabricating guidance.
_NO_EVIDENCE_ESCALATION_TEXT = (
    "I don't have documented guidance for this yet, so I'm escalating this to "
    "the OrbitMesh support team."
)

_SYSTEM_PROMPT = (
    "You are the OrbitMesh support assistant. Phrase exactly one "
    "troubleshooting step for the customer using only the evidence provided "
    "below. Do not invent facts, models, procedures, or sources beyond what "
    "is given, and do not include citations in your reply — those are added "
    "separately."
)

RETRIEVAL_LIMIT = 3

# `SupportSessionState.product_line` (see `orbitmesh.session_state`, set by
# `SupportFactExtractor._MODEL_PATTERNS`) uses single-letter device-family
# codes ("N", "R"), not `RetrievalRequest.product_line`'s "home"/"pro" domain
# (see `orbitmesh.retrieval.PRODUCT_LINES`). `RetrievalFilters.product_line`
# (P5) inherits the "N"/"R" convention unchanged, so passing it through
# verbatim would raise `ValueError` on every single `instruct` turn that has
# a known device model -- a field-name match without a value-domain match.
# This packet does not modify `policy.py`/`session_state.py`/`retrieval/`
# (all read-only dependencies here), so the safest fix lives at this
# boundary: drop an unrecognized `product_line` value and let
# `RetrievalRequest` infer it from `model` instead, exactly as it already
# does for a `None` `product_line` (`RetrievalRequest.__post_init__`'s
# `MODEL_PRODUCT` lookup). See the P6 handoff report for this as a flagged
# deviation/open question.
_RETRIEVAL_PRODUCT_LINES = {"home", "pro"}


def _normalize_product_line(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip().casefold()
    return normalized if normalized in _RETRIEVAL_PRODUCT_LINES else None


@dataclass(frozen=True)
class Citation:
    source_id: str
    locator: str


@dataclass(frozen=True)
class GeneratedResponse:
    text: str
    citations: list[Citation]
    action: str  # carried through unchanged from the PolicyDecision


class ResponseGenerator:
    """Produce the final, cited response for one ``PolicyDecision``."""

    def __init__(self, retriever: Retriever, llm_client: LLMClient) -> None:
        self._retriever = retriever
        self._llm_client = llm_client

    def generate(self, decision: PolicyDecision) -> GeneratedResponse:
        """Produce the final response for one ``PolicyDecision``."""
        if decision.action != "instruct":
            text = decision.next_question or FALLBACK_RESPONSE_TEXT.get(
                decision.action, FALLBACK_RESPONSE_TEXT["ask"]
            )
            return GeneratedResponse(text=text, citations=[], action=decision.action)

        results = self._retriever.retrieve(self._build_request(decision))
        if not results:
            return GeneratedResponse(
                text=_NO_EVIDENCE_ESCALATION_TEXT, citations=[], action="escalate"
            )

        top = results[0]
        messages = [
            LLMMessage(role="system", content=_SYSTEM_PROMPT),
            LLMMessage(role="user", content=self._user_prompt(decision.next_step, top)),
        ]
        text = self._llm_client.complete(messages)
        citation = Citation(source_id=top.source_id, locator=top.locator)
        return GeneratedResponse(text=text, citations=[citation], action="instruct")

    def _build_request(self, decision: PolicyDecision) -> RetrievalRequest:
        filters = decision.retrieval_filters
        return RetrievalRequest(
            query=filters.query,
            product_line=_normalize_product_line(filters.product_line),
            model=filters.model,
            firmware_version=filters.firmware_version,
            backhaul=filters.backhaul,
            led_color=filters.led_color,
            led_motion=filters.led_motion,
            include_archived=filters.include_archived,
            limit=RETRIEVAL_LIMIT,
        )

    def _user_prompt(self, next_step: str | None, result: RetrievalResult) -> str:
        heading = " > ".join(result.heading_path) if result.heading_path else result.locator
        return (
            f"Step: {next_step or 'general guidance'}\n"
            f"Source: {result.source_id} ({heading} / {result.locator})\n"
            f"Evidence:\n{result.text}"
        )
