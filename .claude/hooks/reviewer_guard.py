#!/usr/bin/env python3
"""Agent-scoped PreToolUse guard for the reviewer subagent.

Wired from ``.claude/agents/reviewer.md`` for Edit | Write | NotebookEdit |
Bash | Agent. The reviewer independently re-runs a packet's verification from a
worktree detached at the exact implementation SHA and returns a verdict. It
cannot fix, only judge.

Denied:
  * every edit/write tool and Agent (read-only, no fixes, no nested agents);
  * all Git mutation, dependency installs, network, Docker, ``make eval``;
  * checking out a branch (review happens from detached HEAD);
  * shell operators, redirection, substitution, and interpreter wrappers;
  * running verification while not detached at the expected implementation SHA.

Allowed: read-only Git, ``git switch --detach``/``git checkout <sha>`` to reach
the reviewed commit, and a deterministic verification catalogue. If the
environment provides ``CLAUDE_REVIEW_HEAD_SHA`` the guard also requires HEAD to
equal it. Fail-closed on malformed input or unreadable Git state.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys

EVENT = "PreToolUse"
FULL_SHA = re.compile(r"^[0-9a-f]{40}$")

SHELL_META = re.compile(
    r"(\|\||&&|;|\||`|\$\(|<\(|>\(|>>|>|(?<!\d)<|"
    r"\b(bash|sh|zsh|dash)\s+-c\b|\b(python3?|node|ruby|perl)\s+-c\b|"
    r"\beval\b|\bexec\b|\bxargs\b)"
)

SAFE_GIT = re.compile(
    r"^git\s+(-C\s+\S+\s+)?"
    r"(status|log|show|diff|rev-parse|rev-list|branch|worktree|ls-files|cat-file|"
    r"symbolic-ref|describe|tag|remote|config|merge-base|for-each-ref|shortlog|"
    r"show-ref|blame)\b"
)

ALLOWED_FIRST = re.compile(
    r"^(python3?|pytest|ruff|mypy|make|ls|cat|head|tail|wc|find|grep|rg|diff|"
    r"sort|uniq|realpath|basename|dirname|shasum|sha256sum)\b"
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
        deny("reviewer_guard: could not read hook input; failing closed.")
    if not raw or not raw.strip():
        deny("reviewer_guard: empty hook input; failing closed.")
    try:
        data = json.loads(raw)
    except Exception:
        deny("reviewer_guard: malformed hook JSON; failing closed.")
    if not isinstance(data, dict):
        deny("reviewer_guard: hook input is not an object; failing closed.")
    return data


def git(cwd: str, *args: str) -> tuple[int, str]:
    try:
        r = subprocess.run(
            ["git", "-C", cwd, *args], capture_output=True, text=True, timeout=10
        )
        return r.returncode, r.stdout.strip()
    except Exception:
        return 1, ""


def require_detached_at_expected(cwd: str) -> None:
    """Deny unless HEAD is detached (and equals CLAUDE_REVIEW_HEAD_SHA if set)."""
    code, ref = git(cwd, "rev-parse", "--abbrev-ref", "HEAD")
    if code != 0:
        deny("reviewer_guard: cannot read HEAD state; failing closed.")
    if ref != "HEAD":
        deny(
            "Reviewer must work from a detached HEAD at the exact implementation "
            "SHA, never from a branch. Run: git switch --detach <head_sha>."
        )
    expected = os.environ.get("CLAUDE_REVIEW_HEAD_SHA")
    if expected:
        if not FULL_SHA.match(expected):
            deny("reviewer_guard: CLAUDE_REVIEW_HEAD_SHA is not a full SHA; failing closed.")
        code, head = git(cwd, "rev-parse", "HEAD")
        if code != 0 or head != expected:
            deny(
                "Verification must run at the supplied implementation SHA "
                f"({expected[:12]}…); current HEAD does not match."
            )


def check_bash(data: dict, tool_input: dict) -> None:
    command = tool_input.get("command")
    if not isinstance(command, str) or not command.strip():
        deny("reviewer_guard: missing Bash command; failing closed.")
    cmd = command.strip()
    cwd = data.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()

    # Reaching the reviewed commit is always allowed (detached only).
    if re.match(r"^git\s+(-C\s+\S+\s+)?switch\s+--detach\b", cmd):
        allow()
    if re.match(r"^git\s+(-C\s+\S+\s+)?checkout\s+(-q\s+)?[0-9a-f]{7,40}\s*$", cmd):
        allow()

    if SHELL_META.search(cmd):
        deny("Reviewer runs one plain command at a time: no operators/redirection/wrappers.")

    # No mutation, installs, network, containers.
    if re.search(
        r"\bgit\s+(-C\s+\S+\s+)?(commit|add|merge|rebase|cherry-pick|revert|push|tag|"
        r"reset|restore|stash|update-ref|worktree|clean|switch|checkout|apply|am)\b",
        cmd,
    ):
        deny("Reviewers perform no Git mutation and do not switch to a branch.")
    if re.search(
        r"\b(pip3?|uv|poetry|pipenv|conda)\s+(install|add|sync|pip)\b|\bnpm\s+(install|i|add)\b|"
        r"\byarn\s+add\b|\bpnpm\s+add\b|\bbrew\s+(install|update)\b",
        cmd,
    ):
        deny("Reviewers may not install dependencies; verify what the implementer committed.")
    if re.search(r"\b(curl|wget|nc|ncat|ssh|scp|sftp|ping|telnet)\b", cmd):
        deny("Network access is not allowed during review (offline verification).")
    if re.search(r"\bdocker\b|\bdocker-compose\b|\bkubectl\b", cmd):
        deny("Docker/container commands are not allowed during review.")
    if re.search(r"\bmake\s+eval\b", cmd):
        deny("`make eval` touches the gold set and is out of scope for packet review.")

    if SAFE_GIT.match(cmd):
        allow()  # read-only inspection is fine regardless of HEAD state
    if not ALLOWED_FIRST.match(cmd):
        deny(
            "Command is not in the reviewer verification catalogue (read-only Git, "
            "pytest/python/ruff/mypy, make [non-eval], and file reads)."
        )
    # A verification command: enforce detached HEAD at the expected SHA.
    require_detached_at_expected(cwd)
    allow()


def main() -> None:
    data = load()
    tool = data.get("tool_name") or ""
    tool_input = data.get("tool_input")
    if not isinstance(tool_input, dict):
        deny("reviewer_guard: missing tool_input; failing closed.")

    if tool in ("Edit", "Write", "NotebookEdit"):
        deny("Reviewers have no edit tools — report findings, do not fix them.")
    if tool == "Agent":
        deny("Reviewers may not invoke other agents.")
    if tool == "Bash":
        check_bash(data, tool_input)
    allow()


if __name__ == "__main__":
    main()
