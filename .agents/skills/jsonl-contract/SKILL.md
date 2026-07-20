---
name: jsonl-contract
description: The assignment's JSONL transport contract for ./scripts/chat.sh --jsonl — framing, required fields, action semantics, session continuity, stdout/stderr discipline, and how to run scripts/check_contract.py. Load when building or reviewing the adapter, CLI, or anything that prints to stdout.
---

# JSONL transport contract

`./scripts/chat.sh --jsonl` reads **one JSON object per stdin line** and
writes **exactly one JSON object per input line** to stdout. Nothing else may
touch stdout — banners, logs, progress, warnings all go to stderr.

## Input
```json
{"session_id":"case-1","message":"My node keeps disconnecting"}
```
Reusing a `session_id` continues that conversation (memory of answers and
attempted steps). New id = new session. The process must handle interleaved
sessions on one stream.

## Output (per line; extra fields allowed)
```json
{"response":"...","citations":[{"source_id":"troubleshooting-guide","locator":"N1 node disconnects intermittently"}],"action":"ask"}
```
- `response`: non-empty string.
- `action`: exactly one of `ask` (needs info), `instruct` (giving a step),
  `resolved`, `escalate`.
- `citations`: list of `{source_id, locator}`; `source_id` must be a manifest
  id; `locator` is a section heading. Required for material product claims.

## Rules of thumb
- One safe step at a time → an `instruct` line contains one step, not a list.
- `ask` when device/LED/backhaul/scope is unknown (see corpus-map T12).
- Exit cleanly when stdin closes (checker warns after 10 s).
- First response must be fast enough for the checker's 60 s timeout —
  do heavy init (index load) lazily or before reading stdin, not per line.

## Verify
```bash
python scripts/check_contract.py                  # default: ./scripts/chat.sh --jsonl
python scripts/check_contract.py --command "..."  # alternative adapter
```
It probes two sessions (contract-a ×2, contract-b ×1) and checks JSON framing,
required fields, session survival, no stray stdout, clean shutdown. It does
NOT judge answer quality — passing it is necessary, not sufficient.
`scripts/check_contract.py` itself is protected: fix the adapter, never the
checker.
