#!/usr/bin/env python3
"""Agent-scoped PreToolUse guard for the implementer subagent.

Wired from ``.claude/agents/implementer.md`` for Read | Edit | Write |
NotebookEdit | Bash | Agent. The implementer works one packet in an isolated
worktree, test-first, and reports a full head SHA. It must stay inside packet
scope and never touch the harness, the gold evaluations, secrets, or main.

Denied:
  * reading or writing ``evals/gold/**`` (via file tools *and* Bash);
  * writing ``.claude/**``, the protected corpus/contract/checksums, or
    ``.env*`` (except ``.env.example``);
  * invoking Agent (no nested agents);
  * ``make eval`` or any gold/holdout command;
  * dependency installs, network access, and Docker;
  * merge / rebase / cherry-pick / push / tag and commits on main;
  * shell operators, redirection, substitution, and interpreter wrappers.

Allowed: reading/editing ordinary packet files and a default-deny catalogue of
implementation and verification commands (staging/committing on the packet
branch is further checked by git_guard.py). Fail-closed on malformed input.
"""

from __future__ import annotations

import json
import os
import re
import sys

EVENT = "PreToolUse"

SHELL_META = re.compile(
    r"(\|\||&&|;|\||`|\$\(|<\(|>\(|>>|>|(?<!\d)<|"
    r"\b(bash|sh|zsh|dash)\s+-c\b|\b(python3?|node|ruby|perl)\s+-c\b|"
    r"\beval\b|\bexec\b|\bxargs\b)"
)

# First-token catalogue the implementer may run (subject to the specific
# denials below and to git_guard.py for Git safety).
ALLOWED_FIRST = re.compile(
    r"^(python3?|pytest|ruff|mypy|black|isort|uv|make|ls|cat|head|tail|wc|find|"
    r"grep|rg|diff|mkdir|sort|uniq|realpath|basename|dirname|echo|touch|tree|"
    r"shasum|sha256sum|git)\b"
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
        deny("implementer_guard: could not read hook input; failing closed.")
    if not raw or not raw.strip():
        deny("implementer_guard: empty hook input; failing closed.")
    try:
        data = json.loads(raw)
    except Exception:
        deny("implementer_guard: malformed hook JSON; failing closed.")
    if not isinstance(data, dict):
        deny("implementer_guard: hook input is not an object; failing closed.")
    return data


def rel_path(data: dict, path: str) -> str:
    root = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd")
    if not isinstance(root, str) or not root.strip():
        deny("implementer_guard: project root undeterminable; failing closed.")
    cwd = data.get("cwd")
    base = cwd if isinstance(cwd, str) and cwd.strip() else root
    abs_path = path if os.path.isabs(path) else os.path.join(base, path)
    rp = os.path.realpath(abs_path)
    return os.path.relpath(rp, os.path.realpath(root)).replace(os.sep, "/")


def deny_gold_or_harness(rel: str, writing: bool) -> None:
    if rel == "evals/gold" or rel.startswith("evals/gold/"):
        deny(
            "Implementers may not read or modify evals/gold/. Gold cases stay "
            "independent of the implementation; the runner loads them at runtime."
        )
    if not writing:
        return
    if rel == ".claude" or rel.startswith(".claude/"):
        deny("Implementers may not modify the harness (.claude/**).")
    if rel == "corpus" or rel.startswith("corpus/"):
        deny("The supplied corpus is protected; use tests/fixtures/ for scenarios.")
    if rel == "scripts/check_contract.py":
        deny("scripts/check_contract.py is protected; fix the adapter, not the checker.")


def check_file(data: dict, tool_input: dict, writing: bool) -> None:
    path = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not isinstance(path, str) or not path.strip():
        deny("implementer_guard: missing file path; failing closed.")
    rel = rel_path(data, path)
    base = os.path.basename(rel)
    if base.startswith(".env") and base != ".env.example":
        deny("Implementers may not access .env secrets. Use .env.example.")
    deny_gold_or_harness(rel, writing)
    allow()


def check_bash(tool_input: dict) -> None:
    command = tool_input.get("command")
    if not isinstance(command, str) or not command.strip():
        deny("implementer_guard: missing Bash command; failing closed.")
    cmd = command.strip()

    if SHELL_META.search(cmd):
        deny(
            "Implementers run one plain command at a time: no shell operators, "
            "redirection, substitution, or interpreter wrappers."
        )
    if re.search(r"evals/gold", cmd):
        deny("Implementers may not read or run gold evaluations (evals/gold/).")
    if re.search(r"\bmake\s+eval\b", cmd):
        deny("`make eval` runs the gold evaluation and is off-limits to implementers.")
    if re.search(r"(?<![\w.])\.env\b(?!\.example)", cmd):
        deny("Implementers may not read .env. Use .env.example.")
    if re.search(r"\.claude/", cmd) and not re.match(
        r"^(cat|ls|head|tail|grep|rg|find)\s+[^;|&]*\.claude/(skills|rules|agents|tests)/", cmd
    ):
        deny("Implementers may not touch the harness (.claude/**).")

    # installs / network / containers
    if re.search(
        r"\b(pip3?|uv|poetry|pipenv|conda)\s+(install|add|sync|pip)\b|\bnpm\s+(install|i|add)\b|"
        r"\byarn\s+add\b|\bpnpm\s+add\b|\bbrew\s+(install|update)\b",
        cmd,
    ):
        deny("Dependency installation is not allowed inside a packet.")
    if re.search(r"\b(curl|wget|nc|ncat|ssh|scp|sftp|ping|telnet|http|https)\b", cmd):
        deny("Network access is not allowed inside a packet (offline by default).")
    if re.search(r"\bdocker\b|\bdocker-compose\b|\bkubectl\b", cmd):
        deny("Docker/container commands are not allowed inside a packet.")

    # Git: read-only + staging/committing on the packet branch only.
    if re.match(r"^git\b", cmd):
        if re.search(
            r"\bgit\s+(-C\s+\S+\s+)?(merge|rebase|cherry-pick|revert|push|tag|reset|"
            r"update-ref|worktree|clean|filter-branch|am|format-patch|request-pull)\b",
            cmd,
        ):
            deny(
                "Implementers do not merge, rebase, cherry-pick, push, tag, reset, "
                "or manage worktrees. Work only on your packet branch."
            )
        allow()  # read-only git + add/commit/switch/branch/restore (git_guard governs main)

    if not ALLOWED_FIRST.match(cmd):
        deny(
            "Command is not in the implementer catalogue (python/pytest/ruff/mypy, "
            "uv run, make [non-eval], Git on the packet branch, and file reads)."
        )
    allow()


def main() -> None:
    data = load()
    tool = data.get("tool_name") or ""
    tool_input = data.get("tool_input")
    if not isinstance(tool_input, dict):
        deny("implementer_guard: missing tool_input; failing closed.")

    if tool == "Agent":
        deny("Implementers may not invoke other agents. Do the packet yourself.")
    elif tool == "Read":
        check_file(data, tool_input, writing=False)
    elif tool in ("Edit", "Write", "NotebookEdit"):
        check_file(data, tool_input, writing=True)
    elif tool == "Bash":
        check_bash(tool_input)
    allow()


if __name__ == "__main__":
    main()
