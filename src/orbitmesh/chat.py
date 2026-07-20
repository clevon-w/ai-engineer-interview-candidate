"""Shared application-level handler for all chat transports."""

from __future__ import annotations

from typing import Protocol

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


# Short, generic, claim-free text used when the policy decision carries no
# self-authored `next_question` (e.g. `resolved` / `escalate` / `instruct`,
# where any specific wording must come from a later, cited generation step —
# see docs/packets/P5-troubleshooting-policy.md "Non-goals").
_FALLBACK_RESPONSE_TEXT = {
    "resolved": "Glad that's resolved. Let us know if anything else comes up.",
    "escalate": "This needs a specialist — I'm escalating this to the OrbitMesh support team.",
    "instruct": "Let's try the next troubleshooting step for your device.",
    "ask": "Could you share a bit more detail about the issue?",
}


class ChatService:
    """Validate requests and turn deterministic session state into one
    troubleshooting-policy decision per turn."""

    def __init__(
        self,
        session_state_service: SessionStateService | None = None,
        policy: TroubleshootingPolicy | None = None,
    ) -> None:
        self._session_state_service = session_state_service or SessionStateService()
        self._policy = policy or TroubleshootingPolicy()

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
        text = decision.next_question or _FALLBACK_RESPONSE_TEXT.get(
            decision.action, _FALLBACK_RESPONSE_TEXT["ask"]
        )
        return TransportResponse(response=text, citations=[], action=decision.action)
