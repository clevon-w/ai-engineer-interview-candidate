"""Shared application-level handler for all chat transports."""

from __future__ import annotations

from typing import Protocol

from orbitmesh.generation import FALLBACK_RESPONSE_TEXT, ResponseGenerator
from orbitmesh.policy import PolicyDecision, TroubleshootingPolicy
from orbitmesh.session_state import ConfirmationStatus, SessionFacts, SessionStateService
from orbitmesh.transport import TransportResponse


class ChatHandler(Protocol):
    """Application interface consumed by interactive and JSONL transports."""

    def handle(self, session_id: str, message: str) -> TransportResponse:
        """Handle one validated chat turn for a session."""
        ...


class RequestValidationError(ValueError):
    """Raised when a transport request does not meet the shared input contract."""


class ChatService:
    """Validate requests and turn deterministic session state into one
    troubleshooting-policy decision per turn.

    When no `ResponseGenerator` is supplied, `ChatService` keeps the original
    placeholder-text / empty-citations behavior (no retrieval, no LLM call) —
    this is the default used by `make test` and by every caller that does not
    have a live retrieval store. Only `orbitmesh.cli`'s real entry point wires
    a `ResponseGenerator` backed by a live store and LLM client (see
    docs/packets/P6-llm-integration.md "Integration point").
    """

    def __init__(
        self,
        session_state_service: SessionStateService | None = None,
        policy: TroubleshootingPolicy | None = None,
        response_generator: ResponseGenerator | None = None,
    ) -> None:
        self._session_state_service = session_state_service or SessionStateService()
        self._policy = policy or TroubleshootingPolicy()
        self._response_generator = response_generator

    def handle(self, session_id: str, message: str) -> TransportResponse:
        """Validate and handle one message using the shared response model."""
        if not isinstance(session_id, str) or not session_id.strip():
            raise RequestValidationError("session_id must be a non-empty string")
        if not isinstance(message, str):
            raise RequestValidationError("message must be a string")

        state = self._session_state_service.handle_user_turn(session_id, message)
        decision = self._policy.decide(state)

        if decision.needs_confirmation and state.pending_confirmation is ConfirmationStatus.NONE:
            self._session_state_service.apply_facts(
                session_id,
                SessionFacts(
                    pending_confirmation=ConfirmationStatus.FACTORY_RESET_REQUESTED
                ),
            )

        return self._build_response(decision)

    def _build_response(self, decision: PolicyDecision) -> TransportResponse:
        if self._response_generator is not None:
            generated = self._response_generator.generate(decision)
            citations = [
                {"source_id": citation.source_id, "locator": citation.locator}
                for citation in generated.citations
            ]
            return TransportResponse(
                response=generated.text, citations=citations, action=generated.action
            )
        text = decision.next_question or FALLBACK_RESPONSE_TEXT.get(
            decision.action, FALLBACK_RESPONSE_TEXT["ask"]
        )
        return TransportResponse(response=text, citations=[], action=decision.action)
