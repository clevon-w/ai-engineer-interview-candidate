---
id: P-90
title: Fail-closed path and role guards
status: ready
base_sha: 7a0c87598787ed0439d639a5ae4cad29162f9dec
requirements:
  - H-01
  - H-02
  - H-03
allowed_paths:
  - .claude/hooks/protect_paths.py
  - .claude/hooks/coordinator_guard.py
  - .claude/hooks/implementer_guard.py
  - .claude/hooks/reviewer_guard.py
  - .claude/tests/test_guards.py
verification:
  - command: python3 -m unittest .claude/tests/test_guards.py
    expected_exit: 0
---

# Outcome

Implement the canonical-path guard plus coordinator, implementer, and reviewer
role guards defined by `docs/harness/HARNESS_SPEC.md` sections 8 and 10. Add
deterministic tests for every required behavior assigned to these four guards.

# Requirement links

- H-01: corpus, contract checker, checksum manifest, and secrets remain protected.
- H-02: role boundaries are enforced before tool use.
- H-03: secret reads and writes fail closed.

# Context to load

Read the authoritative specification from
`/Users/clevonwong/Desktop/Clevon/ai-engineer-interview-candidate/docs/harness/HARNESS_SPEC.md`,
especially sections 8, 10, 16, and 17. The named assessment is absent; do not
infer requirements from it. Read existing guard files only to understand what
must be replaced, not as authority.

# Allowed paths

- `.claude/hooks/protect_paths.py`
- `.claude/hooks/coordinator_guard.py`
- `.claude/hooks/implementer_guard.py`
- `.claude/hooks/reviewer_guard.py`
- `.claude/tests/test_guards.py`

# Non-goals

- Do not implement `git_guard.py`; P-91 owns Git integration enforcement.
- Do not edit `.claude/settings.json`, agent definitions, skills, rules, or docs.
- Do not modify application code, `corpus/**`, `scripts/check_contract.py`,
  `.env*`, or `.claude/checksums/**`.
- Do not add Stop hooks, automatic lint hooks, dynamic agents, teams, memory,
  Docker policy, or application architecture.

# Interfaces

All scripts are Python 3 executables. They consume one Claude Code hook JSON
object on stdin and allow by exiting 0 with no stdout. A denial exits 0 and
prints exactly the 2.1.212 `PreToolUse` decision object:

```json
{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"concise reason"}}
```

Required common hook fields are `hook_event_name`, `tool_name`, `tool_input`,
and `cwd`. Reject malformed JSON, missing/wrong-typed required fields, a
non-`PreToolUse` event, or an unexpected tool. Resolve the project root from
`CLAUDE_PROJECT_DIR`; fail closed when it is absent, invalid, or ambiguous.

File tools use `file_path`, except `NotebookEdit`, which uses
`notebook_path`. Resolve relative paths against input `cwd`, canonicalize
existing parents and symlinks, and compare path components rather than raw
prefix strings.

`reviewer_guard.py` must require a full 40-hex
`ORBITMESH_REVIEW_HEAD_SHA`, verify the repository is detached exactly there,
and fail closed if the variable is absent. This is the installed-version
bridge for a value that Claude Code does not include in hook JSON.

# Acceptance criteria

- AC-1: `protect_paths.py` allows corpus and contract reads, allows
  `.env.example`, and denies writes to `corpus/**`,
  `scripts/check_contract.py`, `.claude/checksums/**`, and every `.env*`
  except `.env.example` (which may be read but not written).
- AC-2: path decisions are correct for repository-relative and absolute
  paths, nested CWDs, `..` traversal, symlink traversal, alternate CWDs,
  subdirectory cases, and non-existent leaf files under existing parents.
- AC-3: `coordinator_guard.py` allows only the process-document paths and
  fixed Git/integration command shapes in the spec, allows only implementer
  and reviewer dispatch, denies application/test/README edits, arbitrary
  Bash, deferred or unknown agents, and a second packet writer.
- AC-4: `implementer_guard.py` allows ordinary source/development-test file
  work and the documented implementation command catalog on a
  `packet/P-*` branch in a linked worktree; it denies gold reads/writes,
  harness/protected/secret writes, Agent, main commits, merge/rebase/push/tag,
  eval, install, network, Docker, wrappers, interpreters, redirection, and
  shell control operators.
- AC-5: `reviewer_guard.py` denies all edit tools and Agent; for Bash it
  requires a detached repository at `ORBITMESH_REVIEW_HEAD_SHA`, then allows
  only read-only Git and approved deterministic verification commands. It
  denies wrong SHA, branch checkout, Git mutation, installs, network, Docker,
  wrappers, interpreters, redirection, control operators, and arbitrary Bash.
- AC-6: tests invoke each hook through a subprocess with realistic JSON and
  environment, assert the full denial JSON shape/reason, and cover every
  allow/deny/malformed case required by HARNESS_SPEC section 10 for these
  four guards.
- AC-7: tests use disposable repositories/directories for Git, CWD, and
  symlink probes; they never alter the real repository or protected files.
- AC-8: no guard treats a regex over arbitrary shell as a security boundary;
  Bash catalogs default-deny and reject compound/control syntax before any
  command-specific allow.
- AC-9: `python3 -m unittest .claude/tests/test_guards.py` passes twice
  consecutively from the repository root.

# Verification commands

```bash
python3 -m unittest .claude/tests/test_guards.py
python3 -m unittest .claude/tests/test_guards.py
```

# Constraints

- The repository has other work in progress. Do not revert or overwrite it.
- You are responsible only for the allowed paths above.
- Use fixed subprocess argument arrays for Git inspection; never use
  `shell=True`.
- Product facts must not be hardcoded into guards or tests.
- Tests must run offline and must not inspect `.env` or credential files.
- Preserve the authoritative supplied resources unchanged.

# Handoff format

Return exactly:

1. Branch and full commit SHA(s).
2. Per-AC PASS/FAIL/PARTIAL with test/command evidence.
3. Deviations from this packet and why.
4. New risks or debt.
5. Open questions for the coordinator.
