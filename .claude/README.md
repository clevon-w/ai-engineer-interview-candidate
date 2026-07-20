# Claude Code harness (bootstrap)

Minimum viable harness that develops the OrbitMesh assignment with independent
implementation and review, deterministic protection of supplied files, and
exact-SHA gated integration. Specification: `docs/harness/HARNESS_SPEC.md`.
Rationale: `docs/decisions.md`.

## Pinned Claude Code version
**`2.1.212`** — the validated target. Do not run the harness on an unvalidated
version. To adopt a newer one: update this pin, re-run the full validation
procedure below, and record the result here.

## Launch
The main session runs as the **coordinator** (`agent: coordinator` in
`settings.json`). It plans and dispatches; it does not write application code.
Implementer and reviewer are spawned as isolated-worktree subagents.

## Map
- `settings.json` — permissions (default mode, bypass disabled), the Bash
  sandbox (enabled, fail-if-unavailable, offline, secret env stripped),
  `worktree.baseRef: head`, and the two universal PreToolUse hooks.
- `hooks/` — deterministic guards (all fail-closed, all emit the
  `permissionDecision` contract):
  - `protect_paths.py` (Read|Edit|Write|NotebookEdit) — protects corpus,
    `check_contract.py`, checksums, and `.env*` against the file tools.
  - `git_guard.py` (Bash) — force-push/destructive-Git denials, protected/secret
    mutation and staging, and the exact-SHA review-record merge gate.
  - `coordinator_guard.py`, `implementer_guard.py`, `reviewer_guard.py` —
    agent-scoped role limits, wired from each agent's frontmatter.
  - `verify_protected.sh` — checksum backstop retained as a **CI/release
    utility** (not wired as a hook).
- `tests/test_guards.py` — deterministic unit tests for every guard contract;
  the source of truth after any hook/permission change (`python3 …`).
- `checksums/protected.sha256` — pristine hashes of `corpus/**` +
  `scripts/check_contract.py`.
- `agents/` — coordinator, implementer, reviewer (bootstrap roster only).
- `rules/` — `security.md` (always on), `application.md`, `ci.md` (path-scoped).
- `skills/` — `packet-authoring`, `implement-packet`, `review-packet`.

## Diagnostics (run in a session after restart)
`/doctor`, `/agents`, `/hooks`, `/permissions`, `/sandbox`, `/context`,
`/memory` — every intended field must load without warning. `claude doctor`
(non-interactive) checks install health only.

## Validation procedure
1. `claude --version` == `2.1.212`.
2. `shasum -a 256 -c .claude/checksums/protected.sha256` (protected files pristine).
3. `python3 .claude/tests/test_guards.py` — all guard unit tests pass (twice).
4. Live diagnostics above load cleanly.
5. Live tool probes: corpus edit denied, `.env` read denied, nested Agent from
   an implementer denied, gold read denied, reviewer non-detached verification
   denied.
6. Disposable smoke packet: coordinator → implementer → reviewer → exact-SHA
   integration on a throwaway path (see `docs/harness/HARNESS_SPEC.md` §16.7).

## Worktree behaviour
Implementer/reviewer run with `isolation: worktree` based on the committed local
`HEAD` (`worktree.baseRef: head`). Uncommitted coordinator work is intentionally
excluded — commit the harness and packet before dispatch. The reviewer works
from a **distinct** worktree detached at the exact implementation SHA.

## Golden rules
1. Re-run `python3 .claude/tests/test_guards.py` after any change under
   `hooks/` or `settings.json`; get the change reviewed like code.
2. `main` moves only via a reviewed `--no-ff` merge whose `docs/reviews/P-XX.md`
   record pins the exact base/head SHAs — no opaque tokens.
3. Protected files are never edited; if one looks wrong, report it.
