"""Deterministic tests for the human-facing interactive CLI."""

from __future__ import annotations

import io
import json
import os
import subprocess
import unittest
from pathlib import Path
from typing import Any

from orbitmesh.chat import ChatService
from orbitmesh.cli import run_interactive, run_jsonl
from orbitmesh.transport import TransportResponse


ROOT = Path(__file__).resolve().parents[1]
CHAT_COMMAND = [str(ROOT / "scripts" / "chat.sh")]


class RecordingService:
    """Record the shared handler calls made by either transport."""

    def __init__(self, response: TransportResponse | None = None) -> None:
        self.calls: list[tuple[str, str]] = []
        self.response = response or TransportResponse(
            response="Please provide more information.", citations=[], action="ask"
        )

    def handle(self, session_id: str, message: str) -> TransportResponse:
        self.calls.append((session_id, message))
        return self.response


class FailingService:
    def handle(self, session_id: str, message: str) -> TransportResponse:
        del session_id, message
        raise RuntimeError("secret internal detail")


class InterruptingInput:
    def readline(self) -> str:
        raise KeyboardInterrupt


class InteractiveCliTests(unittest.TestCase):
    def run_loop(
        self,
        user_input: Any,
        service: Any,
        session_id: str = "interactive-test",
    ) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        return_code = run_interactive(
            user_input,
            stdout,
            stderr,
            service=service,
            session_id_factory=lambda: session_id,
        )
        return return_code, stdout.getvalue(), stderr.getvalue()

    def test_multiple_messages_share_one_session_and_separate_runs_do_not(self) -> None:
        identifiers = iter(["run-one", "run-two"])
        first_service = RecordingService()
        first_stdout = io.StringIO()
        first_stderr = io.StringIO()
        first_return_code = run_interactive(
            io.StringIO("first message\nsecond message\nexit\n"),
            first_stdout,
            first_stderr,
            service=first_service,
            session_id_factory=lambda: next(identifiers),
        )

        second_service = RecordingService()
        second_stdout = io.StringIO()
        second_stderr = io.StringIO()
        second_return_code = run_interactive(
            io.StringIO("third message\nquit\n"),
            second_stdout,
            second_stderr,
            service=second_service,
            session_id_factory=lambda: next(identifiers),
        )

        self.assertEqual(first_return_code, 0)
        self.assertEqual(second_return_code, 0)
        self.assertEqual(
            first_service.calls,
            [("run-one", "first message"), ("run-one", "second message")],
        )
        self.assertEqual(second_service.calls, [("run-two", "third message")])
        self.assertNotEqual(first_service.calls[0][0], second_service.calls[0][0])
        self.assertEqual(first_stderr.getvalue(), "")
        self.assertEqual(second_stderr.getvalue(), "")

        rendered = first_stdout.getvalue()
        self.assertIn("OrbitMesh Support Assistant", rendered)
        self.assertIn("exit or quit", rendered)
        self.assertIn("You:", rendered)
        self.assertEqual(rendered.count("Assistant:"), 2)

    def test_exit_commands_are_case_insensitive_trimmed_and_not_forwarded(self) -> None:
        for command in ("exit", "quit", " ExIt ", "\tQuIT  "):
            with self.subTest(command=command):
                service = RecordingService()
                return_code, stdout, stderr = self.run_loop(
                    io.StringIO(command + "\n"), service
                )
                self.assertEqual(return_code, 0)
                self.assertEqual(service.calls, [])
                self.assertIn("You:", stdout)
                self.assertNotIn("Traceback", stdout + stderr)

    def test_blank_input_is_not_forwarded(self) -> None:
        service = RecordingService()
        return_code, stdout, stderr = self.run_loop(
            io.StringIO("\n  \t \nordinary message\nexit\n"), service
        )
        self.assertEqual(return_code, 0)
        self.assertEqual(service.calls, [("interactive-test", "ordinary message")])
        self.assertEqual(stdout.count("Assistant:"), 1)
        self.assertEqual(stderr, "")

    def test_eof_and_keyboard_interrupt_exit_cleanly(self) -> None:
        for user_input in (io.StringIO(""), InterruptingInput()):
            with self.subTest(user_input=type(user_input).__name__):
                service = RecordingService()
                return_code, stdout, stderr = self.run_loop(user_input, service)
                self.assertEqual(return_code, 0)
                self.assertEqual(service.calls, [])
                self.assertNotIn("Traceback", stdout + stderr)

    def test_citations_are_rendered_without_exposing_action(self) -> None:
        response = TransportResponse(
            response="A grounded answer.",
            citations=[
                {"source_id": "source-one", "locator": "Section One"},
                {"source_id": "source-two", "locator": "Section Two"},
            ],
            action="instruct",
        )
        service = RecordingService(response)
        return_code, stdout, stderr = self.run_loop(
            io.StringIO("question\nexit\n"), service
        )
        self.assertEqual(return_code, 0)
        self.assertIn("Assistant: A grounded answer.", stdout)
        for expected in ("source-one", "Section One", "source-two", "Section Two"):
            self.assertIn(expected, stdout)
        self.assertNotIn("instruct", stdout)
        self.assertEqual(stderr, "")

    def test_unexpected_internal_error_is_concise_and_nonzero(self) -> None:
        return_code, stdout, stderr = self.run_loop(
            io.StringIO("question\n"), FailingService()
        )
        self.assertNotEqual(return_code, 0)
        self.assertIn("Assistant:", stdout)
        self.assertIn("internal error", stdout)
        self.assertIn("interactive error", stderr)
        self.assertNotIn("secret internal detail", stdout + stderr)
        self.assertNotIn("Traceback", stdout + stderr)

    def test_both_transports_call_the_shared_handler_interface(self) -> None:
        interactive_service = RecordingService()
        interactive_code, _, _ = self.run_loop(
            io.StringIO("interactive message\nexit\n"), interactive_service
        )

        jsonl_service = RecordingService()
        stdout = io.StringIO()
        stderr = io.StringIO()
        jsonl_code = run_jsonl(
            io.StringIO(
                json.dumps({"session_id": "jsonl-session", "message": "jsonl message"})
                + "\n"
            ),
            stdout,
            stderr,
            service=jsonl_service,
        )

        self.assertEqual(interactive_code, 0)
        self.assertEqual(jsonl_code, 0)
        self.assertEqual(
            interactive_service.calls,
            [("interactive-test", "interactive message")],
        )
        self.assertEqual(jsonl_service.calls, [("jsonl-session", "jsonl message")])
        self.assertEqual(json.loads(stdout.getvalue())["action"], "ask")

    def test_response_model_and_shared_service_validate_contract(self) -> None:
        for invalid in (
            {"response": "", "citations": [], "action": "ask"},
            {"response": "answer", "citations": "not-a-list", "action": "ask"},
            {"response": "answer", "citations": [], "action": "unknown"},
        ):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    TransportResponse(**invalid)  # type: ignore[arg-type]

        service = ChatService()
        with self.assertRaises(ValueError):
            service.handle("", "message")
        with self.assertRaises(ValueError):
            service.handle("session", None)  # type: ignore[arg-type]

    def test_real_entry_point_handles_message_then_eof(self) -> None:
        environment = os.environ.copy()
        environment.pop("OPENROUTER_API_KEY", None)
        completed = subprocess.run(
            CHAT_COMMAND,
            cwd=ROOT,
            env=environment,
            input="hello\n",
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        self.assertEqual(completed.returncode, 0)
        self.assertIn("OrbitMesh Support Assistant", completed.stdout)
        self.assertIn("You:", completed.stdout)
        self.assertIn("Assistant:", completed.stdout)
        self.assertNotIn("Traceback", completed.stdout + completed.stderr)


if __name__ == "__main__":
    unittest.main()
