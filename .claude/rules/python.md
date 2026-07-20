---
paths:
  - "src/**"
  - "tests/**"
  - "scripts/**"
---

# Python / application code rules

- Python 3.12; format and lint with ruff (a PostToolUse hook gives feedback on
  every edit). Type hints on public functions; prefer dataclasses/pydantic for
  structured data.
- **No product facts in code.** Product names, LED meanings, procedures, reset
  steps, safety rules, warranty terms, and escalation conditions must come
  from the corpus at retrieval time. Code may encode *mechanisms* (guardrail
  checks, action schema, retrieval filters), never OrbitMesh *facts*.
  Exception: `scripts/check_contract.py` is assignment-supplied.
- In `--jsonl` adapter mode, stdout carries exactly one JSON object per input
  line and nothing else; all diagnostics go to stderr.
- Every module the packet touches gets tests in the same packet. Tests must
  not depend on network or paid APIs unless explicitly marked; the default
  test run must pass offline.
- Updated-document ingestion scenarios use copies under `tests/fixtures/`
  (e.g. `tests/fixtures/corpus_v2/`) — never modified files in `corpus/`.
- Keep the OpenRouter budget in mind: cache embeddings, batch calls, default
  development/test paths to local or mock models.
