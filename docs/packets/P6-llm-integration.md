---
id: P6
title: LLM Integration
status: ready
requirements:
  - R-04
  - R-06
  - R-09
  - R-16
  - R-20
allowed_paths:
  - src/orbitmesh/llm.py
  - src/orbitmesh/generation.py
  - src/orbitmesh/chat.py
  - src/orbitmesh/cli.py
  - tests/test_llm.py
  - tests/test_generation.py
  - tests/test_jsonl_transport.py
  - docs/decisions.md
verification:
  - command: make test
    expected_exit: 0
  - command: python3 scripts/check_contract.py
    expected_exit: 0
---

# Outcome

Wire the now-merged retrieval module (`src/orbitmesh/retrieval`, from `APP-004`)
and a small LLM client abstraction into the response path, so `ChatService`
returns real cited evidence instead of `citations: []` placeholder text for
`instruct` decisions. The LLM's job is narrow: phrase one policy-selected step
using retrieved evidence, and nothing else. It never decides `action`, never
decides whether a factory reset proceeds, and never invents a citation.

# Requirement links

- `R-04`: retrieval runs before any `instruct` response is produced.
- `R-06`: every `instruct` response with a citation cites a real
  `source_id` + `locator` that was actually returned by retrieval for that
  turn — never a fabricated one.
- `R-09`: the retrieval call uses `PolicyDecision.retrieval_filters`
  (product/model/firmware/backhaul/archival) so guidance matches the
  customer's product and current documents.
- `R-16`: when retrieval returns no usable evidence for an `instruct`
  decision, the response falls back to `escalate` — documented paths are
  exhausted, not fabricated.
- `R-20`: `OPENROUTER_API_KEY` (and `OPENROUTER_BASE_URL`) are read from the
  environment via `os.environ`, never hardcoded; the default `make
  test`/`make eval` run makes no network call and needs no key.

# Context to load

Read `README.md` (`## LLM access`), `docs/requirements.md`,
`.claude/rules/application.md`, this packet, `src/orbitmesh/policy.py`
(`PolicyDecision`, `RetrievalFilters`, the symbolic `next_step` labels —
`NEXT_STEP_*` constants), `src/orbitmesh/retrieval/__init__.py`
(`RetrievalRequest`, `RetrievalResult`, `Retriever`), `src/orbitmesh/chat.py`
(current integration point), `.env.example` (`OPENROUTER_BASE_URL` shape —
do not read `.env`), and the preloaded `implement-packet` skill.

Note: `pyproject.toml` currently declares zero third-party dependencies;
`src/orbitmesh/ingestion/store.py` talks to Qdrant with stdlib
`urllib.request` only. Follow that precedent — implement the OpenRouter HTTP
call with `urllib.request`, not `requests`/`httpx`, unless a dependency
already exists in the project for this. If you genuinely need one, stop and
report it in the handoff rather than adding it unannounced.

# Non-goals

- No structured-extraction call to the LLM (the compressed milestone plan
  marks this "if convenient" — skip it; deterministic extraction from `P4`
  already covers required facts). Note this as a documented limitation in the
  handoff, not a silent omission.
- No change to `TroubleshootingPolicy` or `SupportFactExtractor` decision
  logic — `action`, confirmation gating, and escalation stay exactly as `P5`
  left them. This packet only adds evidence and phrasing underneath an
  already-decided `instruct`.
- No guardrail framework (prompt injection detection, secret scanning,
  citation-allowlist enforcement as a reusable module) — that is `P7`. You
  may rely on the structural fact that citations here are only ever built
  from what retrieval actually returned (see below); do not build a general
  guardrail layer.
- Do not touch `corpus/**`, `scripts/check_contract.py`,
  `.claude/checksums/**`, `.env*`, `evals/gold/**`, or anything under
  `src/orbitmesh/ingestion/**` / `src/orbitmesh/retrieval/**` (read-only
  dependencies for this packet).
- Do not spend real OpenRouter credit in tests. The default test/eval run
  must be fully offline.

# New module: `src/orbitmesh/llm.py`

```python
@dataclass(frozen=True)
class LLMMessage:
    role: str  # "system" | "user"
    content: str

class LLMError(RuntimeError):
    """Raised when the LLM call fails after retry, or returns unusable output."""

class LLMClient(Protocol):
    def complete(self, messages: list[LLMMessage]) -> str: ...

class FakeLLMClient:
    """Deterministic, offline, no network or randomness. Default for
    tests, `make eval`, and CI (R-20, R-24's offline mode)."""
    def complete(self, messages: list[LLMMessage]) -> str: ...

class OpenRouterClient:
    """Real client: stdlib urllib POST to
    f'{base_url}/chat/completions' (OpenAI-compatible), Authorization:
    Bearer {api_key}, one bounded timeout, one bounded retry on a transient
    failure (connection error / 5xx), then raise LLMError. Reads
    OPENROUTER_API_KEY (required) and OPENROUTER_BASE_URL (optional,
    default from .env.example) from os.environ at construction time — never
    log or embed the key value anywhere, including in LLMError messages."""
    def __init__(self, model: str, api_key: str | None = None,
                 base_url: str | None = None, timeout: float = 15.0) -> None: ...
    def complete(self, messages: list[LLMMessage]) -> str: ...
```

`FakeLLMClient.complete` must be a pure function of its input messages (same
messages in, same string out) — no network, no `random`, no wall-clock
dependence, so tests built on it stay deterministic. A reasonable
implementation: derive the reply from the evidence text already present in
the prompt's user message content (e.g. echo a bounded excerpt of it) — do
not invent new prose that isn't traceable to the input.

Record the chosen default OpenRouter `model` string (only used when
`OpenRouterClient` is actually constructed — never in the default offline
path) as a short new entry in `docs/decisions.md`, including the timeout and
retry policy and why `FakeLLMClient` is the default.

# New module: `src/orbitmesh/generation.py`

```python
@dataclass(frozen=True)
class Citation:
    source_id: str
    locator: str

@dataclass(frozen=True)
class GeneratedResponse:
    text: str
    citations: list[Citation]
    action: str  # carried through unchanged from the PolicyDecision

class ResponseGenerator:
    def __init__(self, retriever: Retriever, llm_client: LLMClient) -> None: ...

    def generate(self, decision: PolicyDecision) -> GeneratedResponse:
        """Produce the final response for one PolicyDecision."""
```

Behavior:

- If `decision.action != "instruct"`: no retrieval or LLM call is needed —
  return `GeneratedResponse` carrying the policy's own `next_question` or a
  short claim-free fallback (reuse the existing `_FALLBACK_RESPONSE_TEXT`
  mapping style already in `chat.py`), `citations=[]`, and the unchanged
  `action`. This mirrors what `ChatService` already does today; moving that
  logic here (or keeping it in `chat.py` and only calling `generate` for the
  `instruct` case) is your call — keep it in exactly one place.
- If `decision.action == "instruct"`: build a `RetrievalRequest` from
  `decision.retrieval_filters` (a mechanical field-by-field mapping — the
  field names were chosen in `P5` specifically to match) plus a small
  `limit` (e.g. 3), call `retriever.retrieve(request)`.
  - If the result tuple is empty: **do not instruct without evidence.**
    Return `action="escalate"` instead, with a short claim-free escalation
    message and `citations=[]`. This is the `R-16` "insufficient
    documentation" fallback the milestone plan calls for.
  - If results exist: build an `LLMMessage` list — a short system message
    describing the assistant's role and that it must only use the provided
    evidence and cite it, and a user message containing `decision.next_step`
    (the symbolic label, as context for *which* step this is) plus the
    top result's `text` (and enough of `heading_path`/`locator` to identify
    it). Call `llm_client.complete(messages)` to get phrased text.
  - The returned `citations` list must be built by the generator itself from
    the actual top `RetrievalResult` (`source_id`, `locator`) — **never**
    parsed out of the LLM's freeform output. This structurally prevents a
    fabricated or LLM-hallucinated citation regardless of what the LLM
    returns, without needing a separate guardrail pass.
  - `action` stays `"instruct"`.

# Integration point

In `src/orbitmesh/chat.py`, replace the current always-empty-citations
response construction: `ChatService` gets a `ResponseGenerator` (constructed
with a `Retriever` and an `LLMClient`, both injectable, defaulting to a
`FakeLLMClient` and — for the retriever — whatever store wiring keeps the
default constructor usable without a live Qdrant instance for tests; if a
fully-offline default `Retriever` isn't practical without a live store,
default `ChatService` to skipping generation and keep today's
placeholder-text/empty-citations behavior when no `ResponseGenerator` is
supplied, and wire the real one only where the caller has a live store —
document whichever choice you make and why). `TransportResponse.citations`
must be built as
`[{"source_id": c.source_id, "locator": c.locator} for c in generated.citations]`
matching the shape the transport contract already expects
(`src/orbitmesh/transport.py`).

In `src/orbitmesh/cli.py`, wire real `QdrantStore` + `Retriever` +
`OpenRouterClient` construction for `make chat` / `./scripts/chat.sh` (the
live path), guarded so that missing `OPENROUTER_API_KEY` produces a clear
stderr error rather than a stack trace, and does not affect `make test`.

# Acceptance criteria

1. AC-1 — `FakeLLMClient.complete` is a pure function: identical
   `list[LLMMessage]` input produces identical output across calls.
2. AC-2 — `OpenRouterClient` never appears in the default `make test` run's
   import/execution path in a way that requires network access or a real
   key; a test simulating a missing `OPENROUTER_API_KEY` raises a clear
   error at client construction, not at call time, and does not print the
   key value anywhere (there is none to print, but assert no exception
   message contains `OPENROUTER_API_KEY`'s value pattern regardless).
3. AC-3 — `OpenRouterClient.complete` retries at most once on a simulated
   transient failure (injected via a fake transport/urlopen), then raises
   `LLMError` on continued failure; a test proves the retry actually
   happened (call count == 2) and that a success on the second attempt
   returns normally (no `LLMError`).
4. AC-4 — for a `PolicyDecision` with `action` other than `"instruct"`,
   `ResponseGenerator.generate` (or the equivalent path in `ChatService`)
   makes no call to the retriever or the LLM client (assert via a spy/mock
   call count of zero) and returns `citations=[]`.
5. AC-5 — for `action="instruct"` with a retriever that returns at least one
   result, `citations` contains exactly the `source_id`/`locator` pairs of
   the result(s) actually used — never a value that doesn't appear in the
   retriever's return value for that call.
6. AC-6 — for `action="instruct"` with a retriever that returns an empty
   result tuple, the generated response has `action="escalate"` and
   `citations=[]` — an `instruct` action is never returned without at least
   one citation.
7. AC-7 — the `RetrievalRequest` built from `decision.retrieval_filters`
   carries the model/backhaul/firmware/product_line/led fields through
   unchanged (a field-by-field mapping test), proving `R-09` targeting
   survives the hand-off from policy to retrieval.
8. AC-8 — a full `ChatService.handle` call for a case that reaches
   `action="instruct"` in `P5`'s policy (e.g. known model, known backhaul,
   no lighter step attempted yet) returns a `TransportResponse` with
   `action="instruct"` and a non-empty `citations` list, using a fake
   retriever + `FakeLLMClient` (fully offline, deterministic).
9. AC-9 — `python3 scripts/check_contract.py` still passes: `citations`
   entries remain `{"source_id": str, "locator": str}`-shaped dicts as the
   transport contract already expects, and stdout stays JSONL-only.
10. AC-10 — `make test` exits 0 with zero network calls made anywhere in the
    suite (no test constructs a real `OpenRouterClient` against
    `openrouter.ai`, and no test requires a live Qdrant instance — retrieval
    in tests uses the same offline/fake `SearchStore` pattern
    `tests/test_retrieval.py` already established).
11. AC-11 — `python3 scripts/check_contract.py` exits 0.
12. AC-12 — `docs/decisions.md` gains one new dated entry recording the
    chosen OpenRouter model string, timeout, retry policy, and the
    offline-default rationale.

# Verification commands

```bash
make test
python3 scripts/check_contract.py
```

No lint or type-check command is currently configured; do not invent one.

# Constraints

- Protected: `corpus/**`, `scripts/check_contract.py`,
  `.claude/checksums/**`, `.env*`, and `evals/gold/**` must not be modified.
- Do not modify `src/orbitmesh/ingestion/**`, `src/orbitmesh/retrieval/**`,
  `src/orbitmesh/policy.py`, or `src/orbitmesh/session_state.py` — this
  packet only consumes their existing public interfaces.
- No third-party dependency additions unless truly unavoidable; if so, stop
  and report it rather than adding it silently.
- Tests must be deterministic and offline; no real OpenRouter or Qdrant
  network calls in `make test`.
- Never print, log, or embed the real `OPENROUTER_API_KEY` value anywhere.

# Handoff report format

Return exactly:

1. Branch + commit SHAs.
2. Per-AC status (PASS/FAIL/PARTIAL) with evidence (test name, command
   output).
3. Deviations from the packet and why.
4. New risks/debt introduced.
5. Open questions for the coordinator.
