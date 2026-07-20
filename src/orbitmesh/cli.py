"""Command-line and JSONL adapter entry point."""

from __future__ import annotations

import json
import sys
from typing import TextIO

from orbitmesh.transport import DummyAgent, TransportResponse, invalid_request_response


def _parse_request(line: str) -> tuple[str, str]:
    request = json.loads(line)
    if not isinstance(request, dict):
        raise ValueError("request must be a JSON object")
    session_id = request.get("session_id")
    message = request.get("message")
    if not isinstance(session_id, str) or not session_id.strip():
        raise ValueError("session_id must be a non-empty string")
    if not isinstance(message, str):
        raise ValueError("message must be a string")
    return session_id, message


def _write_response(response: TransportResponse, stdout: TextIO) -> None:
    stdout.write(json.dumps(response.as_dict(), separators=(",", ":")) + "\n")
    stdout.flush()


def run_jsonl(stdin: TextIO, stdout: TextIO, stderr: TextIO) -> int:
    """Serve requests until stdin reaches EOF, preserving per-session counters."""
    agent = DummyAgent()
    print("orbitmesh JSONL adapter ready", file=stderr, flush=True)
    for line_number, line in enumerate(stdin, start=1):
        if not line.strip():
            continue
        try:
            session_id, _message = _parse_request(line)
            response = agent.reply(session_id)
        except (json.JSONDecodeError, ValueError, TypeError) as error:
            print(f"invalid input: line {line_number}: {error}", file=stderr, flush=True)
            response = invalid_request_response()
        _write_response(response, stdout)
    return 0


def main(arguments: list[str] | None = None) -> int:
    """Run the supported command-line mode."""
    args = sys.argv[1:] if arguments is None else arguments
    if args != ["--jsonl"]:
        print("usage: chat.sh --jsonl", file=sys.stderr)
        return 2
    return run_jsonl(sys.stdin, sys.stdout, sys.stderr)
