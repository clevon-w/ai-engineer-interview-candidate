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

## Decisions locked (ADR-003)
Python 3.12 + uv · supplied Qdrant via Docker · keep .claude/ in submission ·
develop local (no pushes until near submission).

## Next action
1. Restart Claude Code so settings.json hooks are live (scripts verified;
   wiring activates on restart).
2. Review + merge harness/setup into main via the gate.
3. Phase 1: finalize requirements, run corpus-analyst, seed evals/gold/.
Still open (plan §15): OpenRouter budget/model preference, LLM-judge spend cap,
per-packet review depth (opus everywhere vs sonnet for low-risk packets).

## Notes
- Protected: corpus/**, scripts/check_contract.py, .env* — hook-enforced.
- Re-run `bash .claude/hooks/run_drill.sh` after any hook/permission change.
