# OrbitMesh Support Assistant — project brief

Take-home assignment: a corpus-grounded CLI support chatbot for the fictional
OrbitMesh Wi-Fi products. Full spec: `README.md`. Nothing about the assignment
may be satisfied by weakening the assignment itself.

## Interface (required by the assignment)

`make setup | ingest | chat | test | eval` · `./scripts/ingest.sh` ·
`./scripts/chat.sh --jsonl` · verify transport: `python scripts/check_contract.py`

## Protected — never modify, under any circumstances

- `corpus/**` and `scripts/check_contract.py` (assignment-supplied; hooks +
  checksums enforce this). Updated-document test scenarios go in `tests/fixtures/`.
- `.env*` (real API key; only `.env.example` may be read or referenced).
- `.claude/checksums/**` (recorded pristine hashes).

If a corpus document seems wrong or contradictory, report it — do not fix it.

## Roles (enforced by hooks + review gate)

- The **coordinator** (main session) plans, writes task packets
  (`docs/packets/`), spawns agents, and merges — it does not write application
  code.
- **Implementers** work in isolated worktrees on `packet/P-xx-*` branches, one
  packet at a time; they never approve their own work and never touch
  `.claude/` or `evals/gold/`.
- **Reviewers** start fresh, re-run all verification commands themselves, and
  verdict APPROVE/REQUEST_CHANGES. Merges to `main` require an approval token
  in `.claude/approvals/` matching the branch head SHA (hook-enforced).

## Where knowledge lives

- Domain facts & corpus traps → `corpus-map` skill (product lines, LED
  conflicts, archived docs). Product facts must come from the corpus at
  runtime, never be hardcoded.
- Procedures → skills (`implement-packet`, `review-packet`, `packet-authoring`,
  `jsonl-contract`, `eval-methodology`, `redteam-guardrails`, `release-gate`).
- Constraints → `.claude/rules/` (path-scoped). Requirements register →
  `docs/requirements.md`; status → `docs/status.md`; decisions →
  `docs/decisions.md`.

After changing any hook or permission, re-run `bash .claude/hooks/run_drill.sh`.
