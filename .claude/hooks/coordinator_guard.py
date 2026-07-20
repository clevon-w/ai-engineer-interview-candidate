#!/usr/bin/env python3
"""Agent-scoped PreToolUse guard for the coordinator (the main session).

Wired from ``.claude/agents/coordinator.md`` for Edit | Write | NotebookEdit |
Bash | Agent. The coordinator plans, writes packets, records verdicts, and
integrates reviewed commits — it must not author application code or run
arbitrary Bash, and it may dispatch only the active roster.

Allowed:
  * Edit/Write under ``docs/**`` (requirements, decisions, packets, reviews,
    process notes) and ``evals/gold/**`` (independent gold cases);
  * a small Bash catalogue: read-only Git, the exact-SHA integration commands,
    the deterministic guard tests, and checksum verification;
  * dispatching ``implementer`` and ``reviewer``.

Everything else — application/test/README edits, ``.claude/**`` edits,
arbitrary Bash, shell wrappers, and any other agent — is denied. Fail-closed on
malformed input or unresolved state.
"""

from __future__ import annotations

import json
import os
import re
import sys

EVENT = "PreToolUse"
ACTIVE_AGENTS = {"implementer", "reviewer"}

SHELL_META = re.compile(
    r"(\|\||&&|;|\||`|\$\(|<\(|>\(|>>|>|(?<!\d)<|"
    r"\b(bash|sh|zsh|dash)\s+-c\b|\b(python3?|node|ruby|perl)\s+-c\b|"
    r"\beval\b|\bexec\b|\bxargs\b)"
)

# Read-only Git verbs the coordinator may inspect with.
SAFE_GIT = re.compile(
    r"^git\s+(-C\s+\S+\s+)?"
    r"(status|log|show|diff|rev-parse|rev-list|branch|worktree|ls-files|cat-file|"
    r"symbolic-ref|describe|tag|remote|config|merge-base|for-each-ref|shortlog|"
    r"show-ref|reflog)\b"
)


def deny(reason: str) -> None:
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": EVENT,
                    "permissionDecision": "deny",
                    "permissionDecisionReason": reason,
                }
            }
        )
    )
    sys.exit(0)


def allow() -> None:
    sys.exit(0)


def load() -> dict:
    try:
        raw = sys.stdin.read()
    except Exception:
        deny("coordinator_guard: could not read hook input; failing closed.")
    if not raw or not raw.strip():
        deny("coordinator_guard: empty hook input; failing closed.")
    try:
        data = json.loads(raw)
    except Exception:
        deny("coordinator_guard: malformed hook JSON; failing closed.")
    if not isinstance(data, dict):
        deny("coordinator_guard: hook input is not an object; failing closed.")
    return data


def rel_path(data: dict, path: str) -> str:
    root = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd")
    if not isinstance(root, str) or not root.strip():
        deny("coordinator_guard: project root undeterminable; failing closed.")
    cwd = data.get("cwd")
    base = cwd if isinstance(cwd, str) and cwd.strip() else root
    abs_path = path if os.path.isabs(path) else os.path.join(base, path)
    rp = os.path.realpath(abs_path)
    return os.path.relpath(rp, os.path.realpath(root)).replace(os.sep, "/")


def check_write(data: dict, tool_input: dict) -> None:
    path = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not isinstance(path, str) or not path.strip():
        deny("coordinator_guard: missing file path; failing closed.")
    rel = rel_path(data, path)
    if rel.startswith("../"):
        deny("coordinator_guard: write target escapes the project; failing closed.")
    if rel.startswith("docs/") or rel == "docs" or rel.startswith("evals/gold/"):
        allow()
    deny(
        "The coordinator does not author application code, tests, README, or the "
        f"harness. '{rel}' is outside docs/** and evals/gold/**. Write a packet and "
        "dispatch an implementer instead."
    )


def check_bash(tool_input: dict) -> None:
    command = tool_input.get("command")
    if not isinstance(command, str) or not command.strip():
        deny("coordinator_guard: missing Bash command; failing closed.")
    cmd = command.strip()

    # Reject shell operators/redirection/substitution/wrappers first, so a safe
    # prefix like "git status && rm x" cannot slip through the allow-lists.
    if SHELL_META.search(cmd):
        deny(
            "The coordinator may not use shell operators, redirection, "
            "substitution, or interpreter wrappers. Run one plain command."
        )

    # Integration and staging: safety is enforced by git_guard.py.
    if re.match(r"^git\s+(-C\s+\S+\s+)?(merge|commit|add|switch|checkout|restore|init)\b", cmd):
        allow()
    if SAFE_GIT.match(cmd):
        allow()
    # Guard tests + checksum verification.
    if re.match(r"^(python3?|pytest)\s+[^;|&]*\.claude/tests/test_guards\.py", cmd):
        allow()
    if re.match(r"^shasum\s+-a\s+256\s+-c\s+\.claude/checksums/protected\.sha256\s*$", cmd):
        allow()
    if re.match(r"^bash\s+\.claude/hooks/verify_protected\.sh\s*$", cmd):
        allow()
    # Small read-only filesystem helpers.
    if re.match(r"^(ls|cat|head|tail|wc|find|grep|rg|diff|mkdir|sort|uniq|realpath|basename|dirname)\b", cmd):
        allow()
    deny(
        "Command is not in the coordinator catalogue (read-only Git, the "
        "integration commands, guard tests, checksum verify, and basic file "
        "reads). Arbitrary Bash is denied."
    )


def check_agent(tool_input: dict) -> None:
    agent = tool_input.get("subagent_type") or tool_input.get("agent_type") or tool_input.get("agent")
    if not isinstance(agent, str) or not agent.strip():
        deny("coordinator_guard: could not identify the requested agent; failing closed.")
    if agent not in ACTIVE_AGENTS:
        deny(
            f"Agent '{agent}' is not in the active bootstrap roster "
            "(implementer, reviewer). Deferred/unknown agents are denied."
        )
    allow()


def main() -> None:
    data = load()

    # Scope: this guard governs the coordinator, which is the main session and
    # is wired in settings.json. A tool call that originates inside a subagent
    # carries an ``agent_id`` and is already governed by that subagent's own
    # role guard (implementer_guard / reviewer_guard), so this guard applies
    # only to calls with no agent_id (the main session). If a future version
    # sets agent_id on the main session, coordinator rules would apply less
    # strictly there — a review-caught gap, never a wrongly blocked subagent.
    agent_id = data.get("agent_id")
    if isinstance(agent_id, str) and agent_id.strip():
        allow()

    tool = data.get("tool_name") or ""
    tool_input = data.get("tool_input")
    if not isinstance(tool_input, dict):
        deny("coordinator_guard: missing tool_input; failing closed.")

    if tool in ("Edit", "Write", "NotebookEdit"):
        check_write(data, tool_input)
    elif tool == "Bash":
        check_bash(tool_input)
    elif tool == "Agent":
        check_agent(tool_input)
    allow()  # tools outside the matcher are not this guard's concern


if __name__ == "__main__":
    main()
