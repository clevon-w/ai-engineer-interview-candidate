# Requirements register

Atomic, testable requirements extracted from README.md. Each row is referenced
by packets (`Requirements:`) and by `traceability.md`. IDs are stable; add new
ones at the end rather than renumbering.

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
| H-01 | corpus/** and scripts/check_contract.py never modified; checksum-verified in hooks and CI | harness design |
| H-02 | main advances only via reviewed, token-gated merges; implementers cannot approve own work | harness design |
| H-03 | No secrets readable or committable | harness design |
