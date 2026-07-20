# Decision records (ADR-lite)

Newest first. Each: context → decision → consequences. Remaining application-stack ADRs (embedding + chat models, chunking) are added
in Phase 2 from the Plan agent's output.

## ADR-004 — Harness rebuilt to HARNESS_SPEC.md
**Context:** The original harness (ADR-001/002) predated the reviewed
`docs/harness/HARNESS_SPEC.md`. It carried more than the minimum viable
bootstrap (seven agents, opaque approval tokens, Stop/SubagentStop and
PostToolUse hooks, a SessionStart status injection) and had not been validated
against a pinned Claude Code version.
**Decision:** Rebuild to the spec's minimum viable bootstrap, validated against
Claude Code **2.1.212**:
- Active roster is **coordinator, implementer, reviewer** only; deferred agents
  (corpus-analyst, logic-auditor, release-verifier, etc.) are reintroduced in
  their phases.
- The main session runs as the coordinator (`agent: coordinator`), restricted
  by `coordinator_guard.py`.
- Integration uses **exact-SHA `--no-ff --no-commit` merges gated by a
  human-readable `docs/reviews/P-XX.md` record** (base/head SHAs must match) —
  the opaque approval-token model is removed.
- Only PreToolUse hooks: `protect_paths.py` + `git_guard.py` (universal) and the
  three agent-scoped role guards. No Stop/SubagentStop/PostToolUse/SessionStart
  hooks. All guards fail closed and are covered by `.claude/tests/test_guards.py`.
- A Bash **sandbox** (enabled, fail-if-unavailable, offline, secret env
  stripped) plus `worktree.baseRef: head`.
- Rules consolidated to `security.md` (always on), `application.md`, `ci.md`.
**Consequences:** Smaller, auditable, and version-pinned. Live-config checks
(diagnostics, the real-config smoke packet, and whether the coordinator's
frontmatter guard fires on the main session) require a Claude Code restart to
activate `settings.json`. `verify_protected.sh` is kept as a CI/release utility,
not a hook.

## ADR-003 — Stack, infra, and submission choices (user-decided)
**Context:** Four harness/project questions needed human judgment before
Phase 1 could proceed (plan §15).
**Decision:**
- **Language/tooling:** Python 3.12 + uv (matches `check_contract.py` and the
  RAG ecosystem).
- **Vector DB:** the supplied Qdrant service via docker-compose (not an
  embedded store). `make setup`/`ingest` bring it up with `docker compose up
  -d --wait`; Docker must be available on dev and CI runners.
- **Ship the harness:** `.claude/` stays in the submitted repo as evidence of
  process; the design note (R-25 q7) describes it.
- **Qdrant/Docker is an application choice, not a harness mandate.** Per
  HARNESS_SPEC §8, the harness itself imposes no vector store or container
  requirement (no Docker-socket access, empty sandbox `allowedDomains`). This
  ADR records the *application's* infrastructure decision; the harness stays
  neutral, and a packet that needs Docker/network must request it explicitly.
- **Remote:** develop locally; no branch pushes until near submission. The
  GitHub Actions workflow (P7) is authored and validated locally
  (`act`/manual dry-run) and only runs on the remote once pushed at the end.
**Consequences:**
- CI's "no paid credentials" rule (R-24) constrains **models/embeddings**, not
  the vector DB — Qdrant runs as a service container in Actions, so CI still
  needs a local/mock embedding path plus the Qdrant service. Document both.
- Docker is now a hard dependency of `make setup`; the release gate's
  clean-room run must have Docker, and README must state it.
- Keeping `.claude/` in-repo means the harness itself is part of the reviewed
  artifact — hold it to the same review bar as application code.
- Local-only until the end defers real Actions runs; mitigate by validating
  the workflow offline so the first remote run isn't the first real test.

## ADR-002 — Subagents + files over agent teams
**Context:** The workflow needs role separation (implement vs. review vs.
audit) with fresh context, not concurrent peer chatter. Agent teams are
experimental (behind `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS`) with known
session-resumption limits.
**Decision:** Use subagents coordinated through in-repo files (packets,
requirements register, human-readable review records) and SendMessage for
repair continuations. Reject agent teams. No per-agent persistent memory.
(The approval-token mechanism this originally named was replaced by review
records in ADR-004.)
**Consequences:** Fully auditable state in git; reviewers are fresh by
construction; no dependency on an experimental flag. Coordination is mostly
serial, which suits a shared src tree.

## ADR-001 — Layered deterministic protection
*(Principle current; the specific hook wiring below is superseded by ADR-004 —
`bash_guard.py`→`git_guard.py`, the Stop-hook backstop→a CI/release utility,
approval tokens→review records, `doc_writer_guard`/`run_drill.sh` removed.)*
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
