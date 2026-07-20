"""Offline end-to-end tests for the JSONL transport adapter."""

from __future__ import annotations

import json
import os
import queue
import subprocess
import threading
import unittest
from pathlib import Path
from typing import Any

import orbitmesh


ROOT = Path(__file__).resolve().parents[1]
CHAT_COMMAND = [str(ROOT / "scripts" / "chat.sh"), "--jsonl"]
ALLOWED_ACTIONS = {"ask", "instruct", "resolved", "escalate"}
_EOF = object()


def _read_lines(stream: Any, output: "queue.Queue[object]") -> None:
    for line in stream:
        output.put(line)
    output.put(_EOF)


class AdapterProcess:
    """Drive one long-lived adapter while enforcing response flush timeouts."""

    def __init__(self) -> None:
        environment = os.environ.copy()
        environment.pop("OPENROUTER_API_KEY", None)
        self.process = subprocess.Popen(
            CHAT_COMMAND,
            cwd=ROOT,
            env=environment,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        assert self.process.stdin is not None
        assert self.process.stdout is not None
        assert self.process.stderr is not None
        self._stdout: "queue.Queue[object]" = queue.Queue()
        self._reader = threading.Thread(
            target=_read_lines,
            args=(self.process.stdout, self._stdout),
            daemon=True,
        )
        self._reader.start()
        self._finished = False

    def send(self, raw_line: str) -> dict[str, object]:
        """Send a line and require one flushed JSON-object response."""
        assert self.process.stdin is not None
        self.process.stdin.write(raw_line + "\n")
        self.process.stdin.flush()
        try:
            line = self._stdout.get(timeout=2)
        except queue.Empty as error:
            raise AssertionError("adapter did not flush a response within 2 seconds") from error
        if line is _EOF:
            raise AssertionError("adapter exited before responding")
        self.assert_running()
        parsed = json.loads(str(line))
        if not isinstance(parsed, dict):
            raise AssertionError(f"stdout line is not a JSON object: {line!r}")
        return parsed

    def assert_running(self) -> None:
        if self.process.poll() is not None:
            raise AssertionError(f"adapter exited early with {self.process.returncode}")

    def finish(self) -> tuple[int, list[str], str]:
        """Close stdin, await clean EOF shutdown, and return uncaptured output."""
        if self._finished:
            raise AssertionError("adapter process was already finished")
        self._finished = True
        assert self.process.stdin is not None
        assert self.process.stderr is not None
        self.process.stdin.close()
        try:
            return_code = self.process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=3)
            raise AssertionError("adapter did not exit within 3 seconds of stdin EOF")
        self._reader.join(timeout=1)
        remaining_stdout: list[str] = []
        while not self._stdout.empty():
            item = self._stdout.get_nowait()
            if item is not _EOF:
                remaining_stdout.append(str(item))
        stderr = self.process.stderr.read()
        assert self.process.stdout is not None
        self.process.stdout.close()
        self.process.stderr.close()
        return return_code, remaining_stdout, stderr

    def cleanup(self) -> None:
        if self.process.poll() is None:
            self.process.kill()
            self.process.wait(timeout=3)


class JsonlTransportTests(unittest.TestCase):
    def start_adapter(self) -> AdapterProcess:
        adapter = AdapterProcess()
        self.addCleanup(adapter.cleanup)
        return adapter

    def assert_response_shape(self, response: dict[str, object]) -> None:
        self.assertIsInstance(response.get("response"), str)
        self.assertTrue(str(response["response"]).strip())
        self.assertIsInstance(response.get("citations"), list)
        self.assertIn(response.get("action"), ALLOWED_ACTIONS)

    def test_package_is_importable_from_the_created_environment(self) -> None:
        self.assertEqual(orbitmesh.__version__, "0.1.0")
        self.assertIn(".venv", str(Path(orbitmesh.__file__).resolve()))

    def test_process_persists_and_isolates_interleaved_sessions(self) -> None:
        adapter = self.start_adapter()
        first_a = adapter.send(
            json.dumps({"session_id": "session-a", "message": "alpha-secret"})
        )
        first_b = adapter.send(
            json.dumps({"session_id": "session-b", "message": "beta-secret"})
        )
        second_a = adapter.send(
            json.dumps({"session_id": "session-a", "message": "alpha-follow-up"})
        )

        for response in (first_a, first_b, second_a):
            self.assert_response_shape(response)
            self.assertEqual(response["citations"], [])
            self.assertEqual(response["action"], "ask")
            self.assertNotIn("secret", str(response["response"]))

        # None of these turns mention an OrbitMesh model, so the
        # troubleshooting policy asks the same model-identification question
        # every time — proving each session's state stays independent (the
        # follow-up on session-a still has no model on file) without relying
        # on a specific turn counter.
        for response in (first_a, first_b, second_a):
            self.assertIn("N1", str(response["response"]))
            self.assertIn("R5 Pro", str(response["response"]))

        return_code, extra_stdout, stderr = adapter.finish()
        self.assertEqual(return_code, 0)
        self.assertEqual(extra_stdout, [])
        # No OPENROUTER_API_KEY is set for this subprocess (see
        # AdapterProcess.__init__), so the live LLM/retrieval wiring is
        # unavailable; P6's cli.py guard reports that once, clearly, to
        # stderr (never a stack trace) before falling back to the offline
        # placeholder ChatService that every response below already assumes.
        self.assertIn("orbitmesh JSONL adapter ready\n", stderr)
        self.assertIn("OPENROUTER_API_KEY", stderr)
        self.assertNotIn("Traceback", stderr)

    def test_blank_lines_are_ignored_and_each_malformed_line_gets_one_response(self) -> None:
        adapter = self.start_adapter()
        assert adapter.process.stdin is not None
        adapter.process.stdin.write("\n")
        adapter.process.stdin.flush()

        malformed_json = adapter.send("{not-json")
        non_object = adapter.send(json.dumps(["not", "an", "object"]))
        missing_field = adapter.send(json.dumps({"session_id": "session-c"}))
        valid = adapter.send(
            json.dumps({"session_id": "session-c", "message": "hello"})
        )

        for response in (malformed_json, non_object, missing_field, valid):
            self.assert_response_shape(response)
        for response in (malformed_json, non_object, missing_field):
            self.assertIn("Invalid request", str(response["response"]))
        self.assertEqual(valid["action"], "ask")
        self.assertEqual(valid["citations"], [])

        return_code, extra_stdout, stderr = adapter.finish()
        self.assertEqual(return_code, 0)
        self.assertEqual(extra_stdout, [])
        self.assertEqual(stderr.count("orbitmesh JSONL adapter ready"), 1)
        self.assertEqual(stderr.count("invalid input:"), 3)


if __name__ == "__main__":
    unittest.main()
