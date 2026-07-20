# P-NN: <title>

Status: ready
Branch: packet/PNN-<slug>
Requirements: R-xx, R-yy

## Goal
<1–3 sentences: the outcome, not the steps.>

## Scope
<files/modules in play; interfaces this builds on>

## Non-goals
- <explicitly out of scope; what to do instead if it seems needed>

## Interfaces
<function signatures, JSONL fields, CLI flags, env vars this must honor>

## Acceptance criteria
- AC-1: <checkable statement>
- AC-2: ...

## Verification commands
```bash
make test
python scripts/check_contract.py
# packet-specific commands
```

## Constraints
- Protected: corpus/**, scripts/check_contract.py (report, never edit).
- Tests pass offline; anything calling OpenRouter is opt-in and budgeted.
- Rules: .claude/rules/python.md (+ <others relevant>).

## Handoff report format
Return exactly:
1. Branch + commit SHAs.
2. Per-AC status (PASS/FAIL/PARTIAL) with evidence (test name, command output).
3. Deviations from the packet and why.
4. New risks/debt introduced.
5. Open questions for the coordinator.
