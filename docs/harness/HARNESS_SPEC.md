# Claude Code Harness Implementation Specification

## 1. Purpose and scope

This specification defines the minimum Claude Code harness required to develop, review, and release the OrbitMesh Support Assistant safely and reproducibly.

The harness MUST:

- support the repository’s required assignment interfaces;
- maintain independent implementation and review contexts;
- enforce protected paths, secret boundaries, role boundaries, and Git invariants deterministically where possible;
- use current committed local `HEAD` as the source for worktrees;
- remain simpler than the application it supports;
- permit the application architecture to choose its own retrieval and storage implementation;
- pass a disposable end-to-end smoke packet before application implementation begins.

The harness MUST NOT prescribe Qdrant, Docker, or any other application infrastructure not required by the assignment.

During bootstrap, only three agents are active:

1. coordinator;
2. implementer;
3. reviewer.

## 2. Pinned Claude Code version and compatibility requirements

The bootstrap target is Claude Code `2.1.212`.

The harness MUST NOT run on an unvalidated Claude Code version. A newer version MAY be adopted only after:

1. updating the recorded pin;
2. rerunning the complete harness validation procedure;
3. recording the result in the harness documentation.

At specification time, no Claude Code executable is installed in the target environment. Therefore every configuration field below is marked `LIVE VALIDATION REQUIRED`. After bootstrap validation, each status MUST be replaced with `VERIFIED — Claude Code 2.1.212`.

Official configuration references are the current [settings](https://code.claude.com/docs/en/settings), [subagent](https://code.claude.com/docs/en/sub-agents), [worktree](https://code.claude.com/docs/en/worktrees), [hook](https://code.claude.com/docs/en/hooks), and [sandbox](https://code.claude.com/docs/en/sandboxing) documentation.

### Settings field verification ledger

| Configuration field | Required value or use | Status |
|---|---|---|
| `$schema` | Claude Code settings schema URL | LIVE VALIDATION REQUIRED |
| `permissions.defaultMode` | `"default"` | LIVE VALIDATION REQUIRED |
| `permissions.disableBypassPermissionsMode` | `"disable"` | LIVE VALIDATION REQUIRED |
| `permissions.allow` | Minimal documented read-only and role-compatible command rules | LIVE VALIDATION REQUIRED |
| `permissions.ask` | Integration, dependency installation, network use, and other approved state changes | LIVE VALIDATION REQUIRED |
| `permissions.deny` | Protected paths, secret paths, destructive Git, force push, and unapproved external tools | LIVE VALIDATION REQUIRED |
| `sandbox.enabled` | `true` | LIVE VALIDATION REQUIRED |
| `sandbox.failIfUnavailable` | `true` | LIVE VALIDATION REQUIRED |
| `sandbox.autoAllowBashIfSandboxed` | `false` | LIVE VALIDATION REQUIRED |
| `sandbox.allowUnsandboxedCommands` | `false` | LIVE VALIDATION REQUIRED |
| `sandbox.filesystem.denyRead` | Secret files and implementer-inaccessible gold evaluations | LIVE VALIDATION REQUIRED |
| `sandbox.filesystem.allowRead` | `.env.example` where needed to override a broader secret-file rule | LIVE VALIDATION REQUIRED |
| `sandbox.filesystem.denyWrite` | Protected files, secrets, and harness integrity files | LIVE VALIDATION REQUIRED |
| `sandbox.credentials.envVars` | Deny secret environment variables, including `OPENROUTER_API_KEY`, from sandboxed commands | LIVE VALIDATION REQUIRED |
| `sandbox.network.allowedDomains` | Empty during bootstrap and offline test execution | LIVE VALIDATION REQUIRED |
| `sandbox.network.allowAllUnixSockets` | `false` | LIVE VALIDATION REQUIRED |
| `sandbox.network.allowLocalBinding` | `false` unless a packet explicitly requires and validates it | LIVE VALIDATION REQUIRED |
| `worktree.baseRef` | `"head"` | LIVE VALIDATION REQUIRED |
| `hooks.PreToolUse` | Only the hooks specified in this document | LIVE VALIDATION REQUIRED |
| `hooks.PreToolUse[].matcher` | Explicit tool matcher | LIVE VALIDATION REQUIRED |
| `hooks.PreToolUse[].hooks[].type` | `"command"` | LIVE VALIDATION REQUIRED |
| `hooks.PreToolUse[].hooks[].command` | Repository-relative hook command through `CLAUDE_PROJECT_DIR` | LIVE VALIDATION REQUIRED |
| `hooks.PreToolUse[].hooks[].timeout` | Small explicit timeout, normally 10–20 seconds | LIVE VALIDATION REQUIRED |

No `Stop`, `SubagentStop`, `SessionStart`, or `PostToolUse` hooks are permitted during bootstrap.

### Agent frontmatter verification ledger

| Field | Required use | Status |
|---|---|---|
| `name` | Stable unique agent name | LIVE VALIDATION REQUIRED |
| `description` | Concise dispatch criteria and responsibility | LIVE VALIDATION REQUIRED |
| `tools` | Explicit allowlist; omission is prohibited | LIVE VALIDATION REQUIRED |
| `model` | Full pinned model name | LIVE VALIDATION REQUIRED |
| `effort` | Explicit allocation from this specification | LIVE VALIDATION REQUIRED |
| `isolation` | `"worktree"` for implementer and reviewer | LIVE VALIDATION REQUIRED |
| `skills` | YAML list containing only the agent’s bootstrap procedure skill | LIVE VALIDATION REQUIRED |
| `hooks.PreToolUse` | Agent-scoped role guard | LIVE VALIDATION REQUIRED |
| `hooks.PreToolUse[].matcher` | Explicit tool matcher | LIVE VALIDATION REQUIRED |
| `hooks.PreToolUse[].hooks[].type` | `"command"` | LIVE VALIDATION REQUIRED |
| `hooks.PreToolUse[].hooks[].command` | Agent-specific guard command | LIVE VALIDATION REQUIRED |
| `hooks.PreToolUse[].hooks[].timeout` | Small explicit timeout | LIVE VALIDATION REQUIRED |

### Skill frontmatter verification ledger

| Field | Required use | Status |
|---|---|---|
| `name` | Stable skill name | LIVE VALIDATION REQUIRED |
| `description` | Precise trigger and scope | LIVE VALIDATION REQUIRED |

A field is not considered verified merely because the JSON or YAML parses. Verification requires Claude Code to load it without warning and a live probe to demonstrate the intended behavior.

## 3. Minimum viable harness architecture

```text
CLAUDE.md

.claude/
├── README.md
├── settings.json
├── checksums/
│   └── protected.sha256
├── agents/
│   ├── coordinator.md
│   ├── implementer.md
│   └── reviewer.md
├── hooks/
│   ├── protect_paths.py
│   ├── git_guard.py
│   ├── coordinator_guard.py
│   ├── implementer_guard.py
│   └── reviewer_guard.py
├── tests/
│   └── test_guards.py
├── rules/
│   ├── security.md
│   ├── application.md
│   └── ci.md
└── skills/
    ├── packet-authoring/
    │   └── SKILL.md
    ├── implement-packet/
    │   └── SKILL.md
    └── review-packet/
        └── SKILL.md

docs/
├── harness/
│   └── HARNESS_SPEC.md
├── requirements.md
├── decisions.md
├── packets/
│   └── TEMPLATE.md
└── reviews/
    └── TEMPLATE.md
```

The bootstrap MUST NOT create or activate additional agents, persistent state, agent teams, or dynamic agent definitions.

`CLAUDE.md` MUST remain a concise invariant and navigation layer. It MUST NOT contain product-specific support answers.

## 4. Initial agent roster

### Coordinator

Responsibilities:

- maintain requirements and decisions;
- author task packets;
- author independent gold evaluations from corpus-analysis results in later phases;
- dispatch only approved agent types;
- record reviewer verdicts;
- integrate exact approved commits;
- maintain process documentation.

Restrictions:

- MUST NOT author or edit application code;
- MUST NOT run arbitrary Bash;
- MUST NOT bypass the implementer/reviewer workflow;
- MUST NOT modify protected assignment files;
- MAY cause reviewed application code to enter `main` only through the exact integration workflow.

Tools:

- `Read`, `Grep`, `Glob`, `Edit`, `Write`, `Bash`, `Agent`, and `Skill`;
- every state-changing use is restricted by `coordinator_guard.py`;
- Agent calls are limited to the active roster.

### Implementer

Responsibilities:

- implement exactly one ready task packet;
- work test-first;
- remain within packet scope;
- run packet verification;
- commit its work and report the resulting full SHA.

Restrictions:

- MUST NOT invoke Agent or any nested agent;
- MUST NOT read, modify, or execute gold evaluations;
- MUST NOT modify `.claude/**`, protected files, secrets, or approval evidence;
- MUST NOT merge, rebase, push, or work on `main`;
- MUST NOT approve its own work.

Tools:

- `Read`, `Grep`, `Glob`, `Edit`, `Write`, `Bash`, and `Skill`;
- `Agent`, browser, web, and MCP tools are absent;
- Bash is limited to the approved command catalog and packet verification commands.

### Reviewer

Responsibilities:

- review one immutable implementation commit;
- inspect the exact diff from packet base to implementation head;
- independently rerun every packet verification command;
- return `APPROVE` or `REQUEST_CHANGES`.

Restrictions:

- MUST NOT edit or fix code;
- MUST NOT invoke Agent;
- MUST NOT install dependencies;
- MUST NOT perform Git mutations;
- MUST NOT rely on the implementer’s transcript or claimed test results.

Tools:

- `Read`, `Grep`, `Glob`, `Bash`, and `Skill`;
- Bash is restricted to read-only Git and approved verification commands.

## 5. Deferred agent roster

Deferred agents MUST NOT be active during bootstrap.

### Corpus analyst

Added when corpus ingestion, retrieval, and evaluation-case authoring begin.

- Read-only.
- Produces corpus inventory, contradiction analysis, product-line boundaries, and gold-case seeds.
- Does not modify corpus or application code.
- Does not receive an existing expected-answer map when performing an independent refresh.

### Logic auditor

Added after retrieval, conversation state, citations, and guardrails operate end-to-end.

- Combines troubleshooting-logic review, citation-fidelity review, prompt-injection testing, product-line confusion testing, safety testing, and warranty-claim testing.
- Runs black-box cases before reading implementation source.
- Converts confirmed failures into regression recommendations.

A separate red-team agent MUST NOT be added unless the combined role becomes demonstrably overloaded.

### Release verifier

Added only when the documented application interface is complete.

- Operates from a fresh detached worktree at the exact local `main` SHA.
- Follows README literally.
- Returns evidence-backed PASS or FAIL.
- Does not fix release failures.

## 6. Model and effort allocation

| Agent | Model | Effort |
|---|---|---:|
| Coordinator | `claude-opus-4-8` | high |
| Implementer | `claude-sonnet-5` | high |
| Reviewer | `claude-opus-4-8` | high |
| Corpus analyst | `claude-sonnet-5` | high |
| Logic auditor | `claude-opus-4-8` | high |
| Release verifier | `claude-sonnet-5` | medium |

Full model names MUST be used rather than moving aliases. Model availability and frontmatter interpretation require live validation against the pinned Claude Code version.

Fable, xhigh, and max effort are not part of the normal harness. They MAY be introduced only through a recorded decision after a repeated problem demonstrates that the approved allocation is insufficient.

## 7. Context-loading strategy

Context MUST be loaded progressively.

### Always loaded

`CLAUDE.md` contains only:

- protected-path rules;
- required repository interfaces;
- role boundaries;
- source-of-truth locations;
- product-fact/runtime-corpus invariant;
- offline and stdout-discipline invariants;
- packet and review workflow references.

`CLAUDE.md` SHOULD remain under 80 lines.

### Path-scoped rules

- `security.md`: secrets, protected files, sandbox, external-input boundaries.
- `application.md`: application-code conventions, runtime grounding, JSONL stdout discipline, offline defaults.
- `ci.md`: deterministic CI and release invariants.

### Agent skills

Each active agent preloads exactly one procedural skill:

- coordinator → `packet-authoring`;
- implementer → `implement-packet`;
- reviewer → `review-packet`.

No corpus document, gold evaluation, mutable status report, or implementation transcript is loaded automatically.

### Packet-specific context

A packet MAY direct an agent to load an additional skill only when required by that packet. Examples include JSONL transport, evaluation methodology, corpus analysis, logic auditing, or release verification.

Reviewer input is limited to:

- packet path;
- packet `base_sha`;
- implementation `head_sha`.

The reviewer MUST NOT receive the implementer’s reasoning, transcript, or handoff claims before reaching its verdict.

## 8. Permission and sandbox policy

Permissions are defense in depth, not a substitute for hooks or the OS sandbox.

### Global policy

The harness MUST:

- use default permission mode;
- disable bypass-permissions mode;
- enable the Bash sandbox;
- fail startup if the sandbox is unavailable;
- prohibit unsandboxed commands;
- avoid automatically approving Bash merely because it is sandboxed;
- deny access to `.env*` except `.env.example`;
- deny protected-file writes;
- deny secret environment variables from sandboxed commands;
- deny network access during bootstrap and default test execution;
- deny force push and destructive Git operations.

The effective configuration MUST be inspected because settings from user, project, local, and managed scopes may merge.

### Bash policy

Arbitrary Bash MUST NOT be considered safely restricted by regex matching.

Role guards MUST use a small command catalog and default-deny commands outside it. Regex MAY recognize a known command shape, but MUST NOT be presented as a security boundary for arbitrary shell behavior.

Commands containing shell control operators, redirection, command substitution, shell wrappers, or unsanctioned interpreters MUST be denied unless a specific tested exception exists.

Repository test commands remain capable of executing repository code. Their risk is reduced through:

- isolated worktrees;
- protected-path sandbox rules;
- secret-variable removal;
- offline execution;
- tracked-tree cleanliness checks;
- explicit command approval.

### Application architecture neutrality

The harness MUST NOT:

- require Qdrant;
- require Docker;
- grant routine Docker-socket access;
- choose a vector store on behalf of application design.

Any such choice requires a separate application decision based on assignment needs, offline behavior, setup reliability, and evaluation reproducibility.

## 9. Git and worktree workflow

All worktrees MUST use the current committed local `HEAD`.

Uncommitted coordinator changes are not valid packet inputs. Before dispatch:

1. the harness and packet MUST be committed;
2. the coordinator worktree MUST be clean;
3. packet `base_sha` MUST equal current local `HEAD`.

### Implementer worktree

- Created through `isolation: worktree`.
- Based on local `HEAD`.
- Uses branch `packet/P-XX-slug`.
- Contains exactly one active packet.
- No second writer may run concurrently during bootstrap.

### Reviewer worktree

- Distinct from both coordinator and implementer worktrees.
- Created from local committed `HEAD`.
- Immediately switched to `git switch --detach <implementation_head_sha>`.
- MUST NOT check out the implementation branch.
- MUST confirm `HEAD` equals the supplied full SHA before review.

### Integration

Integration MUST preserve the exact reviewed implementation commit as a parent in Git history.

The approved workflow is:

1. confirm `main` is at packet `base_sha`;
2. confirm the review verdict approves the full implementation SHA;
3. require user confirmation for the exact integration command;
4. run `git merge --no-ff --no-commit <implementation_head_sha>`;
5. abort immediately if a conflict occurs;
6. add the human-readable review record;
7. verify the pending merge tree equals the reviewed implementation tree except for the review record;
8. create the merge commit.

Squash, cherry-pick, rebase, and conflict resolution on `main` are prohibited. If `main` moved after packet dispatch, the implementation MUST be rebased or recreated on a packet branch and reviewed again at a new SHA.

## 10. Hook contracts

Hooks enforce deterministic boundaries only. They MUST NOT attempt to judge semantic correctness, task completion, or response quality.

All hooks consume Claude Code hook JSON on stdin. Required common fields are:

- `hook_event_name`;
- `tool_name`;
- `tool_input`;
- `cwd`.

A hook MUST deny when required fields are missing, malformed, ambiguous, or cannot be resolved safely.

A normal allow exits successfully without fabricating evidence. A denial returns the installed-version-validated denial structure with a concise reason.

### `protect_paths.py`

**Trigger**

`PreToolUse` for `Read`, `Edit`, `Write`, and `NotebookEdit`.

**Expected input**

- tool name;
- file or notebook path from `tool_input`;
- invocation `cwd`;
- project root from the validated Claude Code environment.

**Allowed behavior**

- read `.env.example`;
- read protected corpus and contract files;
- edit ordinary files when the active role permits them;
- normalize repository-relative and absolute paths before deciding.

**Denied behavior**

- read any `.env*` other than `.env.example`;
- write `corpus/**`;
- write `scripts/check_contract.py`;
- write `.claude/checksums/**`;
- write any `.env*`;
- access a protected target through `..`, a symlink, an alternate CWD, or another path alias.

**Fail-closed behavior**

Deny if:

- JSON is malformed;
- the path field is absent;
- the project root cannot be determined;
- canonicalization fails;
- the resolved path is ambiguous.

**Required tests**

- direct relative path;
- absolute path;
- nested CWD;
- `..` traversal;
- symlink traversal;
- `.env`, `.env.local`, `.env.production`, nested `.env*`;
- `.env.example` allowed;
- corpus and contract reads allowed;
- corpus, contract, checksum, and secret writes denied;
- malformed and incomplete JSON denied.

### `git_guard.py`

**Trigger**

`PreToolUse` for `Bash`.

**Expected input**

- command string;
- invocation `cwd`;
- current branch or detached state;
- repository status obtained through fixed subprocess argument arrays.

**Allowed behavior**

- documented read-only Git commands;
- implementer staging and committing on an approved packet branch;
- coordinator exact-SHA integration through the approved merge workflow;
- merge abort after a conflict.

**Denied behavior**

- force push;
- destructive clean;
- hard reset;
- branch or worktree force deletion;
- direct application commit on `main`;
- cherry-pick, squash, rebase, revert, or update-ref on `main`;
- protected or secret staging;
- implementation merge from a branch name instead of the approved full SHA;
- integration when `main` differs from packet `base_sha`;
- integration without `--no-ff --no-commit`;
- completion of a merge without a matching review record;
- merge-commit content that differs from the reviewed tree except for its review record.

**Fail-closed behavior**

Deny if:

- hook input is malformed;
- the command cannot be parsed as one approved command;
- repository state cannot be read;
- current branch or merge state is ambiguous;
- required SHAs are not full valid commit IDs;
- packet or review evidence cannot be validated.

The hook MUST NOT attempt to secure arbitrary Bash side effects. Role guards and the sandbox provide that boundary.

**Required tests**

- read-only Git allowed;
- packet-branch add and commit allowed;
- main commit denied;
- force and force-with-lease denied;
- clean, hard reset, branch deletion, worktree force removal denied;
- cherry-pick, rebase, revert, update-ref denied;
- protected staging denied;
- branch-name merge denied;
- stale base denied;
- stale approval SHA denied;
- missing `--no-ff` or `--no-commit` denied;
- merge conflict permits abort only;
- exact merge and review-record commit allowed;
- reviewed commit remains the merge commit’s second parent.

### `coordinator_guard.py`

**Trigger**

`PreToolUse` for `Edit`, `Write`, `NotebookEdit`, `Bash`, and `Agent`.

**Expected input**

- tool name;
- path, command, or requested agent type;
- invocation CWD;
- active application phase where relevant.

**Allowed behavior**

- edit `docs/requirements.md`;
- edit `docs/decisions.md`;
- edit `docs/packets/**`;
- create `docs/reviews/**` during the approved integration flow;
- edit independent `evals/gold/**` only after the evaluation phase is activated;
- run fixed read-only Git commands;
- execute the exact integration commands;
- dispatch only currently active approved agents.

**Denied behavior**

- edit application code, tests, runtime configuration, or README deliverables;
- run arbitrary Bash;
- dispatch unapproved, deferred, or dynamic agents;
- invoke parallel writers;
- alter protected files or harness enforcement during ordinary application work.

**Fail-closed behavior**

Deny unrecognized tools, paths, commands, agent types, phases, malformed input, or ambiguous role state.

**Required tests**

- process-document edits allowed;
- application and test edits denied;
- README/design-note edits denied as coordinator-authored application work;
- fixed Git inspection allowed;
- arbitrary Bash denied;
- implementer and reviewer dispatch allowed during bootstrap;
- deferred and unknown agents denied;
- second concurrent writer denied;
- malformed input denied.

### `implementer_guard.py`

**Trigger**

`PreToolUse` for `Read`, `Edit`, `Write`, `NotebookEdit`, `Bash`, and defense-in-depth matching for `Agent`.

**Expected input**

- tool name;
- path, command, or requested agent;
- invocation CWD;
- current branch and worktree state.

**Allowed behavior**

- read and edit ordinary packet-scoped files;
- run commands from the approved implementation catalog;
- run packet verification commands;
- stage and commit on the packet branch.

Packet allowed paths are reviewed against the final diff. Dynamic parsing of arbitrary packet path rules is deferred unless repeated scope drift demonstrates a need.

**Denied behavior**

- read or modify `evals/gold/**`;
- access `.env*` except `.env.example`;
- modify `.claude/**`;
- modify protected files;
- invoke Agent or any nested agent;
- run `make eval` or another gold/holdout command;
- commit on `main`;
- merge, rebase, push, tag, or modify another worktree;
- run arbitrary shell, dependency installation, network access, or Docker.

**Fail-closed behavior**

Deny if agent identity, path, branch, worktree, command, or input cannot be validated.

**Required tests**

- ordinary source and development-test edits allowed;
- gold read and write denied through file tools;
- gold read denied through Bash;
- harness and protected writes denied;
- Agent denied even if accidentally inherited;
- packet-branch commit allowed;
- main commit, merge, push, eval, install, network, and Docker denied;
- shell control operators and interpreter wrappers denied;
- malformed input denied.

### `reviewer_guard.py`

**Trigger**

`PreToolUse` for `Edit`, `Write`, `NotebookEdit`, `Bash`, and defense-in-depth matching for `Agent`.

**Expected input**

- tool name;
- command;
- invocation CWD;
- detached current SHA;
- expected implementation SHA.

**Allowed behavior**

- read-only Git inspection;
- approved deterministic verification commands;
- tracked-tree cleanliness checks.

**Denied behavior**

- all edit and write tools;
- Agent;
- dependency installation;
- network access;
- Git mutation;
- arbitrary shell;
- verification from a SHA other than the supplied implementation SHA.

**Fail-closed behavior**

Deny if the reviewer is not detached at the exact expected SHA, if the command is not in the verification catalog, or if any required state is ambiguous.

**Required tests**

- exact detached SHA accepted;
- wrong SHA and branch checkout denied;
- read-only Git accepted;
- approved test commands accepted;
- edits, Agent, Git mutation, installs, network, Docker, redirection, and arbitrary interpreters denied;
- tracked application changes after verification cause review failure;
- malformed input denied.

## 11. Skills

### Bootstrap skills

#### `packet-authoring`

Used only by the coordinator.

Contains:

- packet schema;
- sizing guidance;
- requirement-linking rules;
- allowed-path and non-goal discipline;
- verification-command catalog;
- readiness checklist.

#### `implement-packet`

Used only by the implementer.

Contains:

- one-packet boundary;
- worktree and branch checks;
- test-first loop;
- verification procedure;
- commit requirements;
- honest handoff format.

#### `review-packet`

Used only by the reviewer.

Contains:

- fresh-context protocol;
- exact-SHA checkout;
- diff and acceptance-criteria review;
- independent command execution;
- clean-tree verification;
- verdict format.

### Phase-added skills

Added only when required:

- `jsonl-contract`;
- `corpus-map`;
- `eval-methodology`;
- `logic-audit`;
- `release-gate`.

Skills MUST remain procedural and concise. Product facts MUST NOT be placed in implementation-facing skills as hardcoded runtime truth.

## 12. Task packet format

Every packet is a committed Markdown file under `docs/packets/`.

Required frontmatter:

```yaml
---
id: P-XX
title: concise outcome
status: ready
base_sha: 40-character commit SHA
requirements:
  - R-XX
allowed_paths:
  - path/**
verification:
  - command: exact approved command
    expected_exit: 0
---
```

Required sections:

1. `Outcome`
2. `Requirement links`
3. `Context to load`
4. `Allowed paths`
5. `Non-goals`
6. `Acceptance criteria`
7. `Verification commands`
8. `Handoff format`

Rules:

- one packet has one coherent outcome;
- `base_sha` MUST equal committed local `HEAD` at dispatch;
- every acceptance criterion MUST be objectively reviewable;
- verification commands MUST come from the approved command catalog or receive an explicit harness decision;
- gold-evaluation paths MUST NOT be included;
- packet context MUST be sufficient without an implementation transcript;
- application architecture choices MUST not be smuggled into a packet without a recorded decision.

## 13. Review record format

Each completed review is recorded under `docs/reviews/P-XX.md`.

Required frontmatter:

```yaml
---
packet_id: P-XX
base_sha: 40-character commit SHA
head_sha: 40-character commit SHA
reviewer: reviewer
verdict: APPROVE
tracked_tree_clean: true
verification:
  - command: exact command
    exit_code: 0
---
```

For `REQUEST_CHANGES`, `verdict` changes accordingly and `tracked_tree_clean` reflects the actual result.

Required sections:

1. `Acceptance criteria`
2. `Verification evidence`
3. `Findings`
4. `Verdict`

An approval record MUST:

- identify the exact reviewed head;
- contain actual command results;
- have no unresolved findings;
- be transcribed from the reviewer’s final output;
- be added during the pending merge so it becomes part of the merge commit.

The review record is human-readable evidence, not a security token. It MUST NOT be stored as an opaque approval file.

## 14. Feature-development workflow

1. Coordinator selects the next vertical capability.
2. Coordinator confirms applicable requirements and decisions.
3. Coordinator writes and commits one ready packet.
4. Coordinator confirms clean local `HEAD`.
5. Coordinator dispatches one implementer.
6. Implementer confirms worktree base and packet branch.
7. Implementer writes failing tests first.
8. Implementer implements only the packet.
9. Implementer runs every verification command.
10. Implementer commits and returns full `head_sha`.
11. Coordinator dispatches a fresh reviewer with packet path, base SHA, and head SHA only.
12. Reviewer detaches at the exact head.
13. Reviewer reruns all verification and returns a verdict.
14. Changes requested return to the same implementer.
15. Every new head receives a complete fresh review.
16. Approved heads enter the exact-SHA integration workflow.
17. Post-merge smoke verification completes before the next packet.

Initial application delivery order:

1. JSONL transport vertical slice;
2. deterministic ingest and retrieval with citations;
3. multi-turn session and troubleshooting state;
4. input/output guardrails and escalation;
5. offline evaluation, updated-document handling, and deliverable documentation.

## 15. Exact-SHA review and integration workflow

### Review

The reviewer MUST:

1. verify packet `base_sha`;
2. verify supplied `head_sha` is a commit;
3. switch to detached `head_sha`;
4. inspect `base_sha...head_sha`;
5. evaluate every acceptance criterion;
6. rerun every verification command;
7. confirm no tracked changes remain;
8. return exactly one verdict.

Valid verdicts are:

```text
APPROVE <full-head-sha>
```

or:

```text
REQUEST_CHANGES
1. file:line — finding, reproduction, expected result, actual result
```

There is no conditional approval.

### Integration

Before integration:

- `main` MUST equal packet `base_sha`;
- the coordinator worktree MUST be clean;
- reviewer approval MUST identify the exact implementation SHA;
- the user MUST approve the exact merge command.

Integration sequence:

```text
git merge --no-ff --no-commit <approved-full-sha>
```

If the merge conflicts:

```text
git merge --abort
```

The conflict MUST be repaired on a packet branch and re-reviewed.

If the merge succeeds:

1. coordinator writes `docs/reviews/P-XX.md`;
2. coordinator stages only the review record beyond the automatic merge result;
3. `git_guard.py` verifies the pending tree;
4. coordinator creates the merge commit.

The implementation SHA MUST remain a parent of the merge commit. Squash, cherry-pick, rebase, and manual conflict resolution on `main` are prohibited.

## 16. Harness validation procedure

Validation occurs in this order.

### 1. Install and pin

- Install Claude Code `2.1.212`.
- Record `claude --version`.
- Refuse to continue if the exact version is unavailable without first updating this specification.

### 2. Static validation

- Parse `settings.json`.
- Validate agent and skill frontmatter.
- Verify protected checksums.
- Confirm no protected file changed.
- Confirm no secret is tracked.

### 3. Claude Code diagnostics

Run and inspect:

- `/doctor`;
- `/agents`;
- `/skills`;
- `/hooks`;
- `/permissions`;
- `/sandbox`;
- `/context`;
- `/memory`.

Every intended configuration field MUST load without warning. The verification ledger MUST then be updated to `VERIFIED — Claude Code 2.1.212`.

### 4. Unit-test hooks

Run `.claude/tests/test_guards.py` against:

- valid allows;
- every documented denial;
- malformed inputs;
- alternate CWDs;
- symlinks;
- path traversal;
- secret variants;
- Git mutation variants;
- exact integration state.

### 5. Live tool probes

Use real Claude Code tool calls to prove:

- file-tool restrictions;
- Bash sandbox restrictions;
- role-specific restrictions;
- nested-agent denial;
- gold-evaluation denial;
- detached-reviewer enforcement.

Synthetic invocation alone is insufficient.

### 6. Worktree validation

Prove:

- implementer worktree begins at invoking local `HEAD`;
- unpushed committed state is present;
- implementer changes do not affect the coordinator checkout;
- reviewer worktree is distinct;
- reviewer is detached at the exact implementation SHA;
- the implementation branch may remain checked out elsewhere without conflict.

### 7. Disposable smoke packet

Before application implementation:

1. create a temporary local clone from the committed harness head;
2. create a harmless packet that adds a probe file under a smoke-only documentation path;
3. run coordinator → implementer → reviewer;
4. obtain exact-SHA approval;
5. perform the approved merge workflow;
6. verify the reviewed commit is a merge parent;
7. verify the review record is part of the merge commit;
8. rerun protected checksums and guard tests;
9. remove the temporary clone.

The smoke packet MUST exercise the real Claude Code configuration, not direct hook-script calls alone.

## 17. Harness readiness acceptance criteria

The harness is ready only when all conditions hold:

1. Claude Code `2.1.212` is installed and recorded.
2. Every configuration field is marked verified against that version.
3. `/doctor` reports no harness configuration errors.
4. Effective agents, skills, hooks, permissions, sandbox, context, and memory match this specification.
5. Only coordinator, implementer, and reviewer are active.
6. No agent inherits undeclared tools.
7. Bypass-permissions mode is disabled.
8. Sandbox startup failure stops Claude Code.
9. Unsandboxed commands are unavailable.
10. `.env*` is unreadable except `.env.example`.
11. Protected files cannot be modified through file tools or Bash.
12. Secret environment variables are absent from sandboxed commands.
13. Arbitrary Bash and shell wrappers are denied for all active roles.
14. Coordinator cannot edit application code.
15. Implementer cannot read gold evaluations.
16. Implementer cannot invoke Agent or another writer.
17. Reviewer cannot edit files or perform Git mutations.
18. Implementer worktrees use committed local `HEAD`.
19. Reviewer uses a distinct worktree detached at the exact implementation SHA.
20. Direct and indirect main-branch mutations outside integration are denied.
21. Integration rejects stale base, stale head, branch-name targets, missing flags, and conflicts.
22. Integration preserves the reviewed commit as a merge parent.
23. Review evidence is human-readable and included in the merge commit.
24. No opaque approval token is used.
25. No Stop or semantic-completion hook is configured.
26. No agent team, persistent memory, dynamic agent, or parallel writer is enabled.
27. No Qdrant or Docker requirement is imposed by the harness.
28. Hook unit tests pass twice consecutively.
29. Live denial probes pass.
30. Protected checksums remain unchanged.
31. The disposable smoke packet completes end to end.
32. The first real JSONL transport packet is ready to dispatch.

## 18. File-by-file bootstrap implementation plan

| File | Bootstrap action |
|---|---|
| `docs/harness/HARNESS_SPEC.md` | Add this normative specification |
| `CLAUDE.md` | Replace with concise invariants, interfaces, role boundaries, and navigation |
| `.claude/settings.json` | Replace with pinned-version-validated permissions, sandbox, worktree, and PreToolUse configuration |
| `.claude/README.md` | Document version pin, launch commands, diagnostics, validation, and worktree behavior |
| `.claude/checksums/protected.sha256` | Retain or regenerate only from verified pristine protected files |
| `.claude/agents/coordinator.md` | Implement coordinator role and agent-scoped guard |
| `.claude/agents/implementer.md` | Implement explicit tools, worktree isolation, model, effort, skill, and guard |
| `.claude/agents/reviewer.md` | Implement explicit tools, detached-SHA protocol, model, effort, skill, and guard |
| `.claude/agents/doc-writer.md` | Remove from bootstrap |
| `.claude/agents/red-team.md` | Remove from bootstrap |
| `.claude/agents/corpus-expert.md` | Remove from bootstrap; reintroduce later as corpus analyst |
| `.claude/agents/logic-auditor.md` | Remove from bootstrap; add in the logic-audit phase |
| `.claude/agents/release-verifier.md` | Remove from bootstrap; add in the release phase |
| `.claude/hooks/protect_paths.py` | Rewrite to the specified canonical-path and fail-closed contract |
| `.claude/hooks/bash_guard.py` | Replace with `git_guard.py` |
| `.claude/hooks/coordinator_guard.py` | Add coordinator path, command, and agent allowlists |
| `.claude/hooks/implementer_guard.py` | Add Read coverage, gold denial, Agent denial, and command catalog |
| `.claude/hooks/reviewer_guard.py` | Add detached-SHA and verification-command enforcement |
| `.claude/hooks/lint_feedback.sh` | Remove |
| `.claude/hooks/verify_protected.sh` | Retain only as an explicit CI/release utility, not a hook |
| `.claude/hooks/run_drill.sh` | Replace with or delegate to the deterministic test suite |
| `.claude/tests/test_guards.py` | Add comprehensive unit tests for all hook contracts |
| `.claude/rules/security.md` | Consolidate protected paths, secrets, sandbox, and external-input boundaries |
| `.claude/rules/application.md` | Consolidate runtime grounding, stdout discipline, offline behavior, and application conventions |
| `.claude/rules/ci.md` | Define deterministic CI and checksum requirements |
| `.claude/skills/packet-authoring/SKILL.md` | Add concise packet procedure |
| `.claude/skills/implement-packet/SKILL.md` | Add concise implementation procedure |
| `.claude/skills/review-packet/SKILL.md` | Add concise review procedure |
| `.claude/skills/corpus-map/` | Exclude from bootstrap; add during corpus phase |
| `.claude/skills/jsonl-contract/` | Exclude from smoke bootstrap; add before the first JSONL application packet |
| `.claude/skills/eval-methodology/` | Exclude from bootstrap; add during evaluation phase |
| `.claude/skills/redteam-guardrails/` | Exclude; later merge into `logic-audit` |
| `.claude/skills/release-gate/` | Exclude from bootstrap; add during release phase |
| `docs/requirements.md` | Make the single requirements, status, evidence, and traceability register |
| `docs/status.md` | Migrate unique content into requirements, then remove |
| `docs/traceability.md` | Migrate unique content into requirements, then remove |
| `docs/decisions.md` | Retain actual decisions; remove premature infrastructure commitments |
| `docs/packets/TEMPLATE.md` | Replace with the packet format in this specification |
| `docs/reviews/TEMPLATE.md` | Add the review-record format in this specification |
| `.gitignore` | Ignore `.claude/worktrees/` and other validated Claude Code worktree artifacts |

## 19. Deferred and explicitly rejected features

### Deferred pending demonstrated need

- corpus analyst;
- logic auditor;
- release verifier;
- corpus-map, JSONL, evaluation, logic-audit, and release skills;
- packet-specific dynamic allowed-path enforcement;
- limited parallelism after dependency-safe work is demonstrated;
- dedicated red-team agent;
- Fable or higher effort;
- structured machine-readable handoff schemas.

### Explicitly rejected

- agent teams;
- persistent memory;
- dynamic agent generation;
- parallel writers during bootstrap;
- opaque approval tokens;
- semantic completion hooks;
- Stop and SubagentStop hooks;
- automatic per-edit formatting or lint hooks;
- mutable SessionStart status injection;
- arbitrary Bash treated as safe through regex matching;
- routine Docker-socket access;
- harness-mandated Qdrant or Docker;
- squash, cherry-pick, or rebase integration;
- reviewer fixes;
- conditional approval;
- routine multi-reviewer panels;
- permanent architect, requirements-analyst, test-strategist, or document-writer agents.

## 20. Known limitations

- Hooks can validate structure, paths, commands, Git state, and exact SHAs; they cannot prove semantic correctness.
- A human-readable review record cannot cryptographically prove reviewer identity. The workflow relies on role separation, the Claude transcript, user confirmation, and exact-SHA checks.
- Running `make` or tests executes repository-controlled code. Isolation, sandboxing, secret removal, and clean-tree checks reduce but do not eliminate that risk.
- Project settings may merge with user or managed settings. Readiness therefore depends on inspecting the effective configuration, not only repository JSON.
- Worktrees include committed local state only. Uncommitted work is intentionally excluded.
- The coordinator can introduce reviewed application changes into `main` through Git integration even though it cannot author application files directly.
- Gold evaluations are process-isolated from implementers, not cryptographically secret from a human with filesystem access.
- External processes outside Claude Code can still modify the repository. Checksums and CI detect such changes but cannot prevent them.
- The one-writer policy favors correctness over throughput.
- The pinned model names depend on provider availability and must be live-validated.
- Network-disabled bootstrap cannot validate online application behavior; online checks belong to an explicitly approved later phase.

# Bootstrap Completion Gate

- [ ] Claude Code `2.1.212` is installed and recorded.
- [ ] Every configuration field is marked verified against the installed version.
- [ ] `/doctor`, `/agents`, `/skills`, `/hooks`, `/permissions`, `/sandbox`, `/context`, and `/memory` match this specification.
- [ ] Only coordinator, implementer, and reviewer are active.
- [ ] Coordinator application-code edits are denied.
- [ ] Implementer gold-evaluation access and nested Agent calls are denied.
- [ ] Reviewer is read-only and detached at the exact implementation SHA.
- [ ] Worktrees begin at current committed local `HEAD`.
- [ ] Protected paths and `.env*` survive all file-tool and Bash probes.
- [ ] Arbitrary Bash, shell wrappers, and destructive Git are denied.
- [ ] Exact-SHA integration preserves the reviewed commit as a merge parent.
- [ ] Review evidence is included in the merge commit without an opaque token.
- [ ] No Stop hook, semantic completion hook, agent team, persistent memory, dynamic agent, or parallel writer is active.
- [ ] The harness imposes no Qdrant or Docker requirement.
- [ ] Hook tests pass twice consecutively.
- [ ] Live Claude Code denial probes pass.
- [ ] Protected checksums remain unchanged.
- [ ] The disposable smoke packet completes implementation, review, and integration.
- [ ] The first real JSONL transport packet is ready.
