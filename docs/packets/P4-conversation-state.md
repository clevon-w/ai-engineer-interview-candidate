---
id: P4
title: Conversation State
status: ready
requirements:
  - R-02
  - R-03
  - R-05
  - R-07
  - R-10
  - R-16
allowed_paths:
  - src/orbitmesh/chat.py
  - src/orbitmesh/session_state.py
  - tests/test_session_state.py
  - tests/test_jsonl_transport.py
verification:
  - command: make test
    expected_exit: 0
  - command: python3 scripts/check_contract.py
    expected_exit: 0
---

# Outcome

Implement Milestone 4 conversation state while Milestone 3 retrieval may still
be in progress elsewhere. Add a compact, typed, in-memory support-session state
service keyed by `session_id`, deterministic extraction of obvious support
facts from user turns, and focused tests. Do not implement retrieval,
troubleshooting policy, next-step selection, or LLM generation.

# Requirement links

- `R-02`: repeated use of a `session_id` continues the same in-memory support
  session; different sessions remain isolated.
- `R-03`: prior answers, attempted steps, and reported outcomes are retained
  across turns.
- `R-05`: this packet only records state needed by later one-step policy; it
  must not choose or emit troubleshooting steps.
- `R-07`: state can represent resolved, escalated, and pending-confirmation
  conditions for later policy code.
- `R-10`: no product procedures or guidance are hardcoded; only deterministic
  fact extraction categories are encoded here.
- `R-16`: escalated status can be represented, but escalation policy remains
  out of scope.

# Context to load

Read `README.md`, `AGENTS.md`, `.claude/rules/application.md` if present,
`docs/requirements.md`, this packet, and the preloaded `implement-packet`
skill. Do not read `.env*`, hidden/gold evaluations, or secrets.

# Implementation allowed paths

The implementation commit may change only:

- `src/orbitmesh/chat.py`
- `src/orbitmesh/session_state.py`
- `tests/test_session_state.py`
- `tests/test_jsonl_transport.py`

Prefer leaving `tests/test_jsonl_transport.py` unchanged unless central handler
integration requires a small assertion adjustment. Do not edit retrieval,
ingestion, corpus, transport contract checker, harness, docs other than this
packet, or packaging metadata.

# State model

Track only fields useful for later troubleshooting:

- product line;
- device model;
- firmware version;
- backhaul type;
- LED colour;
- LED motion;
- primary symptom;
- attempted steps;
- outcomes of attempted steps;
- pending confirmation;
- resolved status;
- escalated status.

Use explicit typed models consistent with the repository's simple Python 3.9+
style. Avoid a generic arbitrary key-value dictionary store. An API like this
is expected, with names adapted to the codebase:

```python
state = session_store.get_or_create(session_id)
facts = extractor.extract(user_text, state)
updated = session_store.update(session_id, facts)
```

# Deterministic extraction

Extract obvious values without an LLM. Support at minimum:

- `N1`;
- `N5 Pro`;
- `R1`;
- `R5 Pro`;
- `wireless`, `Wi-Fi`, `wifi`;
- `Ethernet`, `wired`;
- firmware version patterns such as `1.2.3`, `v1.2.3`, and `firmware 1.2.3`;
- LED colours present in the corpus, derived conservatively from corpus terms
  known to this assignment such as white, blue, amber/orange, red, green, and
  purple;
- `solid`;
- `flashing`;
- `blinking`;
- `pulsing`;
- `burning smell`;
- `overheating`;
- `liquid damage`;
- explicit success or resolution;
- explicit failure after trying a step;
- explicit confirmation or cancellation when a confirmation is pending.

Normalize equivalent terms where appropriate:

- `wired` -> `Ethernet`;
- `blinking` -> `flashing`;
- `wifi` / `Wi-Fi` -> `wireless`.

Keep extraction intentionally shallow. Do not attempt complex natural-language
understanding and do not invoke an LLM.

# State update rules

- New explicit facts fill previously unknown values.
- Later explicit corrections replace older values.
- Omitted facts do not clear unrelated state.
- Suggested actions alone do not create successful outcomes and do not mark
  the issue resolved.
- Only record an outcome when the user reports what happened.
- Preserve attempted-step history without duplicates.
- Do not mark the issue resolved until the user explicitly reports success,
  resolution, fixed behavior, or normal operation.

# Pending confirmation

Support a generic pending confirmation model or enum sufficient for later
factory-reset gating. It must represent:

- no pending confirmation;
- factory-reset confirmation requested;
- user confirmed;
- user declined or cancelled.

Do not provide factory-reset instructions in this milestone.

# Integration boundary

Expose a small service that later policy code can call before retrieval:

```text
incoming message
  -> load session
  -> extract explicit facts
  -> update session state
  -> return updated state
```

Integrate minimally with `ChatService.handle` only if this does not conflict
with retrieval work: instantiate the store/service and update state before the
existing dummy response. Do not expose state in JSONL responses yet and do not
change response wording unless needed to preserve tests.

# Acceptance criteria

- AC-1: `SessionStore.get_or_create` creates a typed default state for a new
  non-empty session id.
- AC-2: messages with the same `session_id` update and return the same logical
  support state across turns.
- AC-3: messages with different `session_id` values do not share product,
  symptom, attempted-step, outcome, confirmation, resolved, or escalated state.
- AC-4: deterministic extraction recognizes and normalizes model, backhaul,
  firmware, LED colour, LED motion, and safety symptoms listed above.
- AC-5: a later explicit correction replaces an old explicit value without
  clearing unrelated values omitted from the later message.
- AC-6: attempted steps are retained without duplicates and reported failure is
  attached to the relevant attempted step.
- AC-7: pending factory-reset confirmation can be requested, confirmed, and
  cancelled/declined.
- AC-8: explicit user-reported success marks the state resolved; suggested
  actions alone do not mark resolved.
- AC-9: escalated status can be represented without implementing escalation
  policy.
- AC-10: the central request-processing path can update state before later
  retrieval/policy, while existing JSONL contract behavior remains valid.
- AC-11: `make test` exits 0.
- AC-12: `python3 scripts/check_contract.py` exits 0.

# Verification commands

```bash
make test
python3 scripts/check_contract.py
```

No lint or type-check command is currently configured; do not invent one.

# Constraints

- Protected: `corpus/**`, `scripts/check_contract.py`, `.Codex/**`,
  `.agents/**`, `.env*`, and `evals/gold/**` must not be modified.
- Do not edit retrieval or ingestion code.
- Tests must be deterministic and offline.
- Keep implementation dependency-free unless the existing project already
  provides a needed dependency.

# Handoff report format

Return exactly:

1. Branch + commit SHAs.
2. Per-AC status (PASS/FAIL/PARTIAL) with evidence (test name, command output).
3. Deviations from the packet and why.
4. New risks/debt introduced.
5. Open questions for the coordinator.
