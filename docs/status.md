# Status board

Injected at every SessionStart. The coordinator keeps this current. One line
per packet; keep it short.

## Phase
Phase 0 — harness build. Application not started.

## Packets
| Packet | Title | Status | Branch | Review |
|---|---|---|---|---|
| (harness) | Claude Code harness | in review | harness/setup | pending |
| P1 | Scaffold + JSONL echo adapter | not created | — | — |
| P2 | Ingestion (chunking, metadata, idempotent re-ingest) | not created | — | — |
| P3 | Retrieval + citations + product-line filtering | not created | — | — |
| P4 | Conversation, session state, action selection | not created | — | — |
| P5 | Guardrails (input + output) | not created | — | — |
| P6 | Eval runner + gold cases | not created | — | — |
| P7 | CI workflow (offline mode + checksum job) | not created | — | — |
| P8 | Design note + README polish | not created | — | — |

## Next action
Complete Phase 1 (requirements finalized + corpus-analyst run) after the
harness branch is reviewed and merged. Open questions in the plan §15 await
the user (stack, vector DB, budget, remote, ship-harness, review depth).

## Notes
- Protected: corpus/**, scripts/check_contract.py, .env* — hook-enforced.
- Re-run `bash .claude/hooks/run_drill.sh` after any hook/permission change.
