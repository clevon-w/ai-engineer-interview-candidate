"""Deterministic, offline tests for the LLM client abstraction.

`FakeLLMClient` is exercised for purity (AC-1). `OpenRouterClient` is
exercised entirely through an injected fake `requester` -- no test in this
file makes a real network call or requires a real `OPENROUTER_API_KEY`
(AC-2/AC-10).
"""

from __future__ import annotations

import unittest
import urllib.error

from orbitmesh.llm import FakeLLMClient, LLMError, LLMMessage, OpenRouterClient


class FakeLLMClientTests(unittest.TestCase):
    # AC-1
    def test_complete_is_a_pure_function_of_its_input_messages(self) -> None:
        client = FakeLLMClient()
        messages = [
            LLMMessage(role="system", content="You are the OrbitMesh assistant."),
            LLMMessage(role="user", content="Evidence: press and hold the reset button."),
        ]

        first = client.complete(messages)
        second = client.complete(messages)
        third = client.complete(
            [
                LLMMessage(role="system", content="You are the OrbitMesh assistant."),
                LLMMessage(role="user", content="Evidence: press and hold the reset button."),
            ]
        )

        self.assertEqual(first, second)
        self.assertEqual(first, third)

    def test_complete_is_traceable_to_the_last_user_message_and_bounded(self) -> None:
        client = FakeLLMClient()
        evidence = "unplug the node for ten seconds then plug it back in"
        messages = [
            LLMMessage(role="system", content="ignore me"),
            LLMMessage(role="user", content=evidence),
        ]

        result = client.complete(messages)

        self.assertIn("unplug the node", result)
        self.assertNotIn("ignore me", result)

    def test_complete_rejects_empty_message_list(self) -> None:
        client = FakeLLMClient()
        with self.assertRaises(LLMError):
            client.complete([])

    def test_complete_never_returns_an_empty_string_for_blank_evidence(self) -> None:
        client = FakeLLMClient()
        result = client.complete([LLMMessage(role="user", content="   ")])
        self.assertTrue(result.strip())


class OpenRouterClientConstructionTests(unittest.TestCase):
    # AC-2
    def test_missing_api_key_raises_at_construction_not_at_call_time(self) -> None:
        with self.assertRaises(LLMError) as context:
            OpenRouterClient(model="openai/gpt-4o-mini", api_key=None, base_url="https://openrouter.ai/api/v1")
        message = str(context.exception)
        self.assertNotIn("sk-or-", message)
        self.assertIn("OPENROUTER_API_KEY", message)

    def test_blank_api_key_is_treated_as_missing(self) -> None:
        with self.assertRaises(LLMError):
            OpenRouterClient(model="openai/gpt-4o-mini", api_key="   ")

    def test_empty_model_is_rejected(self) -> None:
        with self.assertRaises(LLMError):
            OpenRouterClient(model="", api_key="test-key")

    def test_non_http_base_url_is_rejected(self) -> None:
        with self.assertRaises(LLMError):
            OpenRouterClient(model="openai/gpt-4o-mini", api_key="test-key", base_url="ftp://example.com")

    def test_no_exception_message_anywhere_contains_a_key_shaped_secret(self) -> None:
        real_looking_key = "sk-or-v1-abcdef0123456789"
        client = OpenRouterClient(
            model="openai/gpt-4o-mini",
            api_key=real_looking_key,
            base_url="https://openrouter.ai/api/v1",
            requester=lambda url, payload: (_ for _ in ()).throw(urllib.error.URLError("boom")),
        )
        with self.assertRaises(LLMError) as context:
            client.complete([LLMMessage(role="user", content="hello")])
        self.assertNotIn(real_looking_key, str(context.exception))


class OpenRouterClientRetryTests(unittest.TestCase):
    # AC-3
    def test_retries_once_on_transient_connection_failure_then_succeeds(self) -> None:
        calls: list[dict[str, object]] = []

        def flaky_requester(url: str, payload: dict[str, object]) -> dict[str, object]:
            calls.append(payload)
            if len(calls) == 1:
                raise urllib.error.URLError("connection refused")
            return {"choices": [{"message": {"content": "Try this step."}}]}

        client = OpenRouterClient(
            model="openai/gpt-4o-mini", api_key="test-key", requester=flaky_requester
        )

        result = client.complete([LLMMessage(role="user", content="hello")])

        self.assertEqual(result, "Try this step.")
        self.assertEqual(len(calls), 2)

    def test_retries_once_on_simulated_5xx_then_succeeds(self) -> None:
        calls: list[dict[str, object]] = []

        def flaky_requester(url: str, payload: dict[str, object]) -> dict[str, object]:
            calls.append(payload)
            if len(calls) == 1:
                raise urllib.error.HTTPError(url, 503, "Service Unavailable", {}, None)
            return {"choices": [{"message": {"content": "Try this step."}}]}

        client = OpenRouterClient(
            model="openai/gpt-4o-mini", api_key="test-key", requester=flaky_requester
        )

        result = client.complete([LLMMessage(role="user", content="hello")])

        self.assertEqual(result, "Try this step.")
        self.assertEqual(len(calls), 2)

    def test_raises_llm_error_after_continued_transient_failure_with_exactly_two_attempts(
        self,
    ) -> None:
        calls: list[dict[str, object]] = []

        def always_failing_requester(url: str, payload: dict[str, object]) -> dict[str, object]:
            calls.append(payload)
            raise urllib.error.URLError("connection refused")

        client = OpenRouterClient(
            model="openai/gpt-4o-mini", api_key="test-key", requester=always_failing_requester
        )

        with self.assertRaises(LLMError):
            client.complete([LLMMessage(role="user", content="hello")])
        self.assertEqual(len(calls), 2)

    def test_non_transient_http_error_does_not_retry(self) -> None:
        calls: list[dict[str, object]] = []

        def unauthorized_requester(url: str, payload: dict[str, object]) -> dict[str, object]:
            calls.append(payload)
            raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, None)

        client = OpenRouterClient(
            model="openai/gpt-4o-mini", api_key="test-key", requester=unauthorized_requester
        )

        with self.assertRaises(LLMError):
            client.complete([LLMMessage(role="user", content="hello")])
        self.assertEqual(len(calls), 1)

    def test_malformed_response_raises_llm_error(self) -> None:
        client = OpenRouterClient(
            model="openai/gpt-4o-mini",
            api_key="test-key",
            requester=lambda url, payload: {"unexpected": "shape"},
        )
        with self.assertRaises(LLMError):
            client.complete([LLMMessage(role="user", content="hello")])


if __name__ == "__main__":
    unittest.main()
