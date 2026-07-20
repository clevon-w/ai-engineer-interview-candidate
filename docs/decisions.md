# Decision records (ADR-lite)

Newest first. Each: context → decision → consequences. Application-stack ADRs
(language, vector DB, models, chunking) are added in Phase 2 from the Plan
agent's output.

## ADR-002 — Subagents + files over agent teams
**Context:** The workflow needs role separation (implement vs. review vs.
audit) with fresh context, not concurrent peer chatter. Agent teams are
experimental (behind `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS`) with known
session-resumption limits.
**Decision:** Use subagents coordinated through in-repo files (packets, status
board, reviews, approval tokens) and SendMessage for repair continuations.
Reject agent teams. No per-agent persistent memory.
**Consequences:** Fully auditable state in git; reviewers are fresh by
construction; no dependency on an experimental flag. Coordination is mostly
serial, which suits a shared src tree.

## ADR-001 — Layered deterministic protection
**Context:** The corpus and `scripts/check_contract.py` must never change, and
secrets must never leak, regardless of whether a change comes from a file
tool, a bash side effect, or a script — and regardless of prompt wording.
**Decision:** Four layers: (1) settings.json permission deny rules for file
tools and known commands; (2) `bash_guard.py` PreToolUse for bash side effects,
secret reads, the main-branch commit/merge gate, and staged-content
inspection; (3) `verify_protected.sh` checksum backstop at Stop/SubagentStop;
(4) a CI checksum job for changes made outside Claude. Agent-scoped hooks add
per-role limits (implementer, doc-writer). All validated by
`run_drill.sh` before use.
**Consequences:** Bash pattern checks are conservative and may occasionally
deny a legitimate command with a clear reason (accepted trade-off — the
checksum backstop is the real guarantee). Enforcement is deterministic, not
prompt-dependent. Exact permission-pattern spelling is version-sensitive, so
the drill is the source of truth after any CLI upgrade.
