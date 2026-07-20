"""Command-line and JSONL adapter entry point."""

from __future__ import annotations

import json
import sys
from typing import Callable, TextIO, cast
from uuid import uuid4

from orbitmesh.chat import ChatHandler, ChatService, RequestValidationError
from orbitmesh.generation import ResponseGenerator
from orbitmesh.ingestion.store import QdrantStore
from orbitmesh.llm import LLMError, OpenRouterClient
from orbitmesh.retrieval import Retriever
from orbitmesh.transport import TransportResponse, invalid_request_response


# Recorded in docs/decisions.md alongside the timeout/retry policy.
DEFAULT_OPENROUTER_MODEL = "openai/gpt-4o-mini"


def _default_chat_service(stderr: TextIO) -> ChatHandler:
    """Build the live, corpus-grounded `ChatService` for real chat sessions.

    Only used by `main()` (the real `make chat` / `./scripts/chat.sh` entry
    point) -- never by `run_jsonl`/`run_interactive`'s own defaults, which
    stay the offline placeholder `ChatService()` so unit tests that call them
    directly never need a live store or key. If `OPENROUTER_API_KEY` is
    missing (or the client otherwise cannot be constructed), this prints one
    clear diagnostic to stderr and falls back to the same offline placeholder
    behavior rather than crashing with a stack trace.
    """
    try:
        llm_client = OpenRouterClient(model=DEFAULT_OPENROUTER_MODEL)
    except LLMError as error:
        print(
            f"orbitmesh: LLM unavailable ({error}); using placeholder responses "
            "with no citations. Set OPENROUTER_API_KEY to enable cited guidance.",
            file=stderr,
            flush=True,
        )
        return ChatService()
    store = QdrantStore()
    retriever = Retriever(store)
    generator = ResponseGenerator(retriever, llm_client)
    return ChatService(response_generator=generator)


def _parse_request(line: str) -> tuple[str, str]:
    request = json.loads(line)
    if not isinstance(request, dict):
        raise ValueError("request must be a JSON object")
    return cast(str, request.get("session_id")), cast(str, request.get("message"))


def _write_response(response: TransportResponse, stdout: TextIO) -> None:
    stdout.write(json.dumps(response.as_dict(), separators=(",", ":")) + "\n")
    stdout.flush()


def run_jsonl(
    stdin: TextIO,
    stdout: TextIO,
    stderr: TextIO,
    service: ChatHandler | None = None,
) -> int:
    """Serve requests until stdin reaches EOF, preserving per-session counters."""
    handler = service or ChatService()
    print("orbitmesh JSONL adapter ready", file=stderr, flush=True)
    for line_number, line in enumerate(stdin, start=1):
        if not line.strip():
            continue
        try:
            session_id, message = _parse_request(line)
            response = handler.handle(session_id, message)
        except (json.JSONDecodeError, RequestValidationError, ValueError, TypeError) as error:
            print(f"invalid input: line {line_number}: {error}", file=stderr, flush=True)
            response = invalid_request_response()
        _write_response(response, stdout)
    return 0


def _render_interactive(response: TransportResponse, stdout: TextIO) -> None:
    stdout.write(f"Assistant: {response.response}\n")
    if response.citations:
        stdout.write("Sources:\n")
        for citation in response.citations:
            stdout.write(f"  - {citation['source_id']} — {citation['locator']}\n")
    stdout.flush()


def run_interactive(
    stdin: TextIO,
    stdout: TextIO,
    stderr: TextIO,
    service: ChatHandler | None = None,
    session_id_factory: Callable[[], str] | None = None,
) -> int:
    """Run one human-facing session until an exit command or terminal event."""
    handler = service or ChatService()
    make_session_id = session_id_factory or (lambda: str(uuid4()))
    stdout.write("OrbitMesh Support Assistant\n")
    stdout.write("Type exit or quit to end the session.\n")
    stdout.flush()
    try:
        session_id = make_session_id()
        if not isinstance(session_id, str) or not session_id.strip():
            raise ValueError("session ID generation failed")
        while True:
            stdout.write("You: ")
            stdout.flush()
            line = stdin.readline()
            if line == "":
                stdout.write("\n")
                stdout.flush()
                return 0
            message = line.strip()
            if message.lower() in {"exit", "quit"}:
                return 0
            if not message:
                continue
            response = handler.handle(session_id, message)
            _render_interactive(response, stdout)
    except KeyboardInterrupt:
        stdout.write("\n")
        stdout.flush()
        return 0
    except Exception:
        stdout.write("Assistant: Sorry, an internal error occurred.\n")
        stdout.flush()
        stderr.write("interactive error: internal failure\n")
        stderr.flush()
        return 1


def main(arguments: list[str] | None = None) -> int:
    """Run the supported command-line mode."""
    args = sys.argv[1:] if arguments is None else arguments
    if not args:
        return run_interactive(
            sys.stdin, sys.stdout, sys.stderr, service=_default_chat_service(sys.stderr)
        )
    if args == ["--jsonl"]:
        return run_jsonl(
            sys.stdin, sys.stdout, sys.stderr, service=_default_chat_service(sys.stderr)
        )
    print("usage: chat.sh [--jsonl]", file=sys.stderr)
    return 2
