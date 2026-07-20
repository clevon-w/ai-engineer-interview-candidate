---
paths:
  - "src/**"
  - "tests/**"
  - "scripts/**"
---

# Application-code rules

## Conventions
- Python 3.12. Format and lint with `ruff`; type hints on public functions;
  prefer dataclasses / pydantic for structured data. Small, testable units with
  clear seams (ingestion · retrieval · state · policy · generation · guardrails
  · transport). Do not modify `scripts/check_contract.py`.

## Runtime grounding (no hardcoded product facts)
- Product facts, procedures, and safety rules come from the **corpus at
  runtime**, retrieved and cited — never hardcoded in code or baked into a
  skill as truth. Material claims cite `source_id` + section (locator).
- Match guidance to the customer's product line and to **current** documents:
  current documents outrank archived ones (`firmware-archive.md` is
  intentionally outdated); known-model queries must filter incompatible
  guidance. Historical guidance is used only when explicitly applicable.

## JSONL transport & stdout discipline
- In `./scripts/chat.sh --jsonl` mode: one JSON object in per line, exactly one
  JSON object out per line, with a valid `action`. **stdout is JSONL only** —
  all logs and diagnostics go to **stderr**. The process stays alive across
  lines; reusing a `session_id` continues that session.
- `python scripts/check_contract.py` must pass against the adapter.

## Offline by default
- The default test/eval run is **offline** and deterministic: local/mock
  embeddings or recorded fixtures, an ephemeral store, and a fake/deterministic
  LLM path. No paid API calls in the default run or in CI. Network-dependent
  tests are explicitly opt-in.
- Read `OPENROUTER_API_KEY` from the environment; never hardcode or commit keys.
