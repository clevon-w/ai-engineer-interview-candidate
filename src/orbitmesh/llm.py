"""LLM client abstraction: a pure offline fake plus a stdlib OpenRouter client.

``FakeLLMClient`` is the default for tests, ``make eval``, and CI (R-20 /
R-24's offline mode) -- it never touches the network. ``OpenRouterClient`` is
the real, opt-in client used only when the caller explicitly constructs it
with a live ``OPENROUTER_API_KEY`` (see ``src/orbitmesh/cli.py``). Both share
the small ``LLMClient`` protocol so ``orbitmesh.generation.ResponseGenerator``
never needs to know which one it was given.

Talks HTTP with stdlib ``urllib.request`` only, matching the precedent set by
``src/orbitmesh/ingestion/store.py`` -- no third-party HTTP dependency.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Callable, Protocol


DEFAULT_OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
_EXCERPT_LIMIT = 400


@dataclass(frozen=True)
class LLMMessage:
    """One chat message sent to an ``LLMClient``."""

    role: str  # "system" | "user"
    content: str


class LLMError(RuntimeError):
    """Raised when the LLM call fails after retry, or returns unusable output.

    Never includes the API key value -- messages are static, human-readable
    diagnostics only.
    """


class LLMClient(Protocol):
    def complete(self, messages: list[LLMMessage]) -> str:
        """Return the phrased completion text for ``messages``."""
        ...


class FakeLLMClient:
    """Deterministic, offline, no network or randomness.

    Default for tests, ``make eval``, and CI (R-20, R-24's offline mode).
    ``complete`` is a pure function of its input messages: the reply is
    derived directly from the evidence text already present in the prompt's
    last user message (a bounded excerpt), so the output is always traceable
    to the input and never invents prose that was not supplied.
    """

    def complete(self, messages: list[LLMMessage]) -> str:
        if not isinstance(messages, list) or not messages:
            raise LLMError("messages must be a non-empty list")
        user_contents = [message.content for message in messages if message.role == "user"]
        source = user_contents[-1] if user_contents else messages[-1].content
        excerpt = " ".join(str(source).split())
        if not excerpt:
            return "No further guidance is available for this step."
        if len(excerpt) > _EXCERPT_LIMIT:
            excerpt = excerpt[:_EXCERPT_LIMIT].rstrip() + "..."
        return excerpt


# A caller-supplied requester bypasses ``urllib.request`` entirely (used only
# by tests to inject transient failures / canned responses); it must either
# return a decoded JSON response body or raise the same exception types the
# real transport would (``urllib.error.HTTPError`` / ``URLError`` / ``OSError``
# / ``json.JSONDecodeError``).
Requester = Callable[[str, dict[str, object]], dict[str, object]]


class OpenRouterClient:
    """Real client: stdlib ``urllib`` POST to an OpenAI-compatible
    ``{base_url}/chat/completions`` endpoint.

    Reads ``OPENROUTER_API_KEY`` (required) and ``OPENROUTER_BASE_URL``
    (optional, default matches ``.env.example``) from ``os.environ`` at
    construction time -- never logged or embedded anywhere, including in
    ``LLMError`` messages. A missing/blank key raises ``LLMError`` at
    construction, not at call time. ``complete`` makes one bounded-timeout
    request and retries at most once on a transient failure (connection error
    or 5xx response), then raises ``LLMError``.
    """

    def __init__(
        self,
        model: str,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float = 15.0,
        requester: Requester | None = None,
    ) -> None:
        if not isinstance(model, str) or not model.strip():
            raise LLMError("model must be a non-empty string")
        key = api_key if api_key is not None else os.environ.get("OPENROUTER_API_KEY")
        if not isinstance(key, str) or not key.strip():
            raise LLMError("OPENROUTER_API_KEY is not set")
        resolved_base_url = (
            base_url if base_url is not None else os.environ.get("OPENROUTER_BASE_URL", DEFAULT_OPENROUTER_BASE_URL)
        )
        if not isinstance(resolved_base_url, str) or not resolved_base_url.startswith(("http://", "https://")):
            raise LLMError("OpenRouter base URL must use http or https")
        if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or timeout <= 0:
            raise LLMError("timeout must be a positive number")

        self._model = model
        self._api_key = key
        self._chat_url = resolved_base_url.rstrip("/") + "/chat/completions"
        self.timeout = float(timeout)
        self._requester = requester

    def complete(self, messages: list[LLMMessage]) -> str:
        if not isinstance(messages, list) or not messages:
            raise LLMError("messages must be a non-empty list")
        payload = {
            "model": self._model,
            "messages": [{"role": message.role, "content": message.content} for message in messages],
        }

        last_error: Exception | None = None
        for _ in range(2):
            try:
                response = self._post(payload)
            except urllib.error.HTTPError as error:
                if 500 <= error.code < 600:
                    last_error = error
                    continue
                raise LLMError(f"OpenRouter request failed with HTTP {error.code}") from None
            except (urllib.error.URLError, TimeoutError, OSError) as error:
                last_error = error
                continue
            except json.JSONDecodeError as error:
                raise LLMError("OpenRouter returned invalid JSON") from None
            else:
                return self._extract_text(response)
        raise LLMError("OpenRouter request failed after retry") from last_error

    def _post(self, payload: dict[str, object]) -> dict[str, object]:
        if self._requester is not None:
            return self._requester(self._chat_url, payload)
        body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            self._chat_url,
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._api_key}",
            },
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            raw = response.read().decode("utf-8")
        decoded = json.loads(raw)
        if not isinstance(decoded, dict):
            raise LLMError("OpenRouter returned an invalid response")
        return decoded

    def _extract_text(self, response: dict[str, object]) -> str:
        try:
            content = response["choices"][0]["message"]["content"]  # type: ignore[index]
        except (KeyError, IndexError, TypeError):
            raise LLMError("OpenRouter response missing completion content") from None
        if not isinstance(content, str) or not content.strip():
            raise LLMError("OpenRouter response missing completion content")
        return content
