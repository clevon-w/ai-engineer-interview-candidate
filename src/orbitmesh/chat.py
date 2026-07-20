"""Shared application-level handler for all chat transports."""

from __future__ import annotations

from typing import Protocol

from orbitmesh.transport import DummyAgent, TransportResponse


class ChatHandler(Protocol):
    """Application interface consumed by interactive and JSONL transports."""

    def handle(self, session_id: str, message: str) -> TransportResponse:
        """Handle one validated chat turn for a session."""
        ...


class RequestValidationError(ValueError):
    """Raised when a transport request does not meet the shared input contract."""


class ChatService:
    """Validate requests and delegate deterministic state to one agent."""

    def __init__(self, agent: DummyAgent | None = None) -> None:
        self._agent = agent or DummyAgent()

    def handle(self, session_id: str, message: str) -> TransportResponse:
        """Validate and handle one message using the shared response model."""
        if not isinstance(session_id, str) or not session_id.strip():
            raise RequestValidationError("session_id must be a non-empty string")
        if not isinstance(message, str):
            raise RequestValidationError("message must be a string")
        response = self._agent.reply(session_id)
        if not isinstance(response, TransportResponse):
            raise ValueError("agent returned an invalid response type")
        return response
