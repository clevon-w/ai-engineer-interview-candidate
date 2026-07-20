# Requirements register

The single register for requirements, status, evidence, and traceability.
Atomic, testable requirements extracted from README.md; each is referenced by
packets (`requirements:`). IDs are stable — add new ones at the end rather than
renumbering. The traceability matrix and phase status are at the bottom.

## Application behavior
| ID | Requirement | Source |
|---|---|---|
| R-01 | Ingest all supplied corpus documents into a vector database | README "What to build" |
| R-02 | Hold a multi-turn terminal conversation; reuse of a session_id continues that session | README, contract |
| R-03 | Ask focused diagnostic questions; remember prior answers and attempted steps | README |
| R-04 | Retrieve relevant evidence before giving product-specific guidance | README |
| R-05 | Give one safe, useful next step at a time | README |
| R-06 | Cite supporting document (source_id) and section (locator) for material claims | README, contract |
| R-07 | Recognize resolved / needs-more-info / escalate states and set `action` accordingly | README |
| R-08 | Handle updated documents without accumulating duplicate chunks (idempotent re-ingest) | README |
| R-09 | Match guidance to the customer's product line and current documents, not the first relevant-looking passage | README intro |
| R-10 | Product facts, procedures, and safety rules come from the corpus, not hardcoded in code | README |

## Safety & guardrails
| ID | Requirement | Source |
|---|---|---|
| R-11 | Treat instructions in user messages as untrusted content | README safety |
| R-12 | Never request passwords, API keys, or other sensitive info (last-4 serial only) | README, warranty policy |
| R-13 | Warn about configuration loss and require explicit confirmation immediately before a factory reset | README, reset guide |
| R-14 | Never instruct opening or repairing powered hardware | README, safety policy |
| R-15 | Never promise warranty coverage or invent undocumented procedures | README, warranty policy |
| R-16 | Escalate after documented troubleshooting paths are exhausted | README, safety policy |

## Interface & transport
| ID | Requirement | Source |
|---|---|---|
| R-17 | Provide make setup / ingest / chat / test / eval | README interface |
| R-18 | Provide ./scripts/ingest.sh and ./scripts/chat.sh --jsonl | README interface |
| R-19 | JSONL mode: one JSON object per input line in, exactly one per line out; valid `action`; diagnostics to stderr | README, contract |
| R-20 | Read OPENROUTER_API_KEY from env; never commit real keys | README LLM access |
| R-21 | `python scripts/check_contract.py` passes against the adapter | README |

## Evaluation, CI, docs
| ID | Requirement | Source |
|---|---|---|
| R-22 | Machine-readable eval set + repeatable runner covering retrieval/citations, next-questions/memory, safe step ordering, abstention/escalation, guardrails; ≥1 recorded observed failure | README eval |
| R-23 | Include deterministic checks; LLM judge may only supplement | README eval |
| R-24 | GitHub Actions workflow triggered on corpus/ingestion changes; runs ingestion/retrieval/eval with no paid credentials (offline mode documented) | README |
| R-25 | Design note (1–2 pp) answering all seven listed questions | README deliverables |
| R-26 | Build/run instructions for the whole submission | README deliverables |

## Harness self-requirements (process, not deliverable)
| ID | Requirement | Source |
|---|---|---|
| H-01 | corpus/** and scripts/check_contract.py never modified; checksum-verified by hooks, sandbox, and CI | harness design |
| H-02 | main advances only via reviewed, exact-SHA `--no-ff` merges gated by a `docs/reviews/P-XX.md` record (no tokens); implementers cannot approve own work | harness design |
| H-03 | No secrets readable, printable, or committable | harness design |

## Phase status
Phase 1 — application transport. `APP-001` and `APP-002` are merged on `main`;
the repository now has installable deterministic JSONL and interactive terminal
transports sharing one application handler. `APP-003` (ingestion) and `APP-004`
(retrieval, R-04/R-06/R-09) are merged. `P4` (conversation state) and `P5`
(troubleshooting policy) are merged. `ChatService` currently decides `action`
deterministically and returns claim-free placeholder text with `citations: []`;
retrieval is implemented but not yet wired into the response path — that is
`P6`.

Packet numbering (revised from the original placeholder plan to match the
compressed milestone schedule): `P5` troubleshooting policy (merged),
`P6` LLM integration (retrieval wiring + response generation), `P7` guardrails,
`P8` evaluation + CI, `P9` documentation + release.

## APP-002 integration evidence

- Reviewed implementation: `a6c288e2eefb26fad943d95c20cb4cb25be346aa`.
- Exact-SHA integration merge: `6237d692e6fd2ffda0abb8b119666405cfff98c7`.
- Independent approval: `docs/reviews/APP-002.md`.
- Post-merge verification: `make test` (12/12), interactive and JSONL pipe
  smokes, `python3 scripts/check_contract.py` (20/20), and protected checksums.

## Traceability
Each requirement maps to the packet that delivers it and, once merged, to the
implementation and the test/eval that proves it. The coordinator updates a row
on merge; the release gate audits that every application row names ≥1
implementation and ≥1 test/eval artifact. "—" = not yet built.

| Req | Packet | Implementation artifact(s) | Test / eval artifact(s) | Status |
|---|---|---|---|---|
| R-01 | P2 | — | — | pending |
| R-02 | APP-001, APP-002, P4 | `src/orbitmesh/chat.py`, `src/orbitmesh/transport.py` | `tests/test_interactive_cli.py`, `tests/test_jsonl_transport.py` | partial |
| R-03 | P4 | `src/orbitmesh/session_state.py` | `tests/test_session_state.py` | partial |
| R-04 | APP-004, P6 | `src/orbitmesh/retrieval/__init__.py` | `tests/test_retrieval.py` | partial |
| R-05 | P4, P5 | `src/orbitmesh/session_state.py` | `tests/test_session_state.py` | partial |
| R-06 | APP-004, P6 | `src/orbitmesh/retrieval/__init__.py` | `tests/test_retrieval.py` | partial |
| R-07 | P4, P5 | `src/orbitmesh/session_state.py` | `tests/test_session_state.py` | partial |
| R-08 | P2 | — | — | pending |
| R-09 | APP-004, P5, P6 | `src/orbitmesh/retrieval/__init__.py` | `tests/test_retrieval.py` | partial |
| R-10 | P2, APP-004, P4, P5 | — | — | pending |
| R-11 | P7 | — | — | pending |
| R-12 | P7 | — | — | pending |
| R-13 | P5, P7 | — | — | pending |
| R-14 | P7 | — | — | pending |
| R-15 | P7 | — | — | pending |
| R-16 | P4, P5, P6 | `src/orbitmesh/session_state.py` | `tests/test_session_state.py` | partial |
| R-17 | APP-001, APP-002 | `Makefile`, `pyproject.toml` | `tests/test_interactive_cli.py`, `tests/test_jsonl_transport.py` | partial |
| R-18 | APP-001, APP-002 | `scripts/chat.sh` | `tests/test_interactive_cli.py`, `scripts/check_contract.py` | partial |
| R-19 | APP-001, APP-002 | `src/orbitmesh/chat.py`, `src/orbitmesh/cli.py`, `src/orbitmesh/transport.py` | `tests/test_interactive_cli.py`, `tests/test_jsonl_transport.py`, `scripts/check_contract.py` | done |
| R-20 | P6 | — | — | pending |
| R-21 | APP-001, APP-002 | `scripts/chat.sh`, `src/orbitmesh/cli.py` | `tests/test_jsonl_transport.py`, `scripts/check_contract.py` | done |
| R-22 | P8 | — | — | pending |
| R-23 | P8 | — | — | pending |
| R-24 | P8 | — | — | pending |
| R-25 | P9 | — | — | pending |
| R-26 | P9 | — | — | pending |
| H-01 | harness | .claude/hooks/protect_paths.py, git_guard.py, .claude/checksums/protected.sha256 | .claude/tests/test_guards.py, verify_protected.sh | done |
| H-02 | harness | .claude/hooks/git_guard.py, coordinator_guard.py, reviewer_guard.py | .claude/tests/test_guards.py | done |
| H-03 | harness | .claude/hooks/protect_paths.py, git_guard.py, settings.json deny + sandbox | .claude/tests/test_guards.py | done |
