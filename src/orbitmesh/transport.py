"""Deterministic JSONL transport state for the initial application slice."""

from __future__ import annotations

from dataclasses import asdict, dataclass


ALLOWED_ACTIONS = frozenset({"ask", "instruct", "resolved", "escalate"})


@dataclass(frozen=True)
class TransportResponse:
    """Required response fields for one JSONL request."""

    response: str
    citations: list[dict[str, str]]
    action: str

    def __post_init__(self) -> None:
        """Reject responses that do not satisfy the shared transport contract."""
        if not isinstance(self.response, str) or not self.response.strip():
            raise ValueError("response must be a non-empty string")
        if not isinstance(self.citations, list):
            raise ValueError("citations must be a list")
        if self.action not in ALLOWED_ACTIONS:
            raise ValueError(f"unsupported action: {self.action}")

    def as_dict(self) -> dict[str, object]:
        """Return a JSON-serializable representation."""
        return asdict(self)


class DummyAgent:
    """Track only deterministic process-local turn counts per session."""

    def __init__(self) -> None:
        self._turns: dict[str, int] = {}

    def reply(self, session_id: str) -> TransportResponse:
        """Advance one session and return a claim-free placeholder response."""
        turn = self._turns.get(session_id, 0) + 1
        self._turns[session_id] = turn
        return TransportResponse(
            response=f"Session {session_id} turn {turn}: please provide more information.",
            citations=[],
            action="ask",
        )


def invalid_request_response() -> TransportResponse:
    """Return the stable response used for malformed JSONL requests."""
    return TransportResponse(
        response=(
            "Invalid request: expected a JSON object with string session_id "
            "and message fields."
        ),
        citations=[],
        action="ask",
    )
