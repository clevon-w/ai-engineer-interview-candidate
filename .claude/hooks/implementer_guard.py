#!/usr/bin/env python3
"""Agent-scoped PreToolUse guard for the implementer subagent.

Implementers must not touch the harness (.claude/ — includes approval tokens
and hook scripts) or the gold evaluation cases (evals/gold/ — prevents tuning
gold answers to the implementation). Registered in the implementer agent
frontmatter for Edit|Write|NotebookEdit and Bash.
"""

from __future__ import annotations

import json
import os
import re
import sys


def deny(reason: str) -> None:
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": reason,
                }
            }
        )
    )
    sys.exit(0)


FORBIDDEN = (
    (".claude", "Implementers may not touch .claude/ (harness, approval tokens, hooks)."),
    (
        "evals/gold",
        "Implementers may not read or modify evals/gold/ — gold cases stay independent of the "
        "implementation. The runner may load them at runtime (e.g. via make eval).",
    ),
)


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError:
        sys.exit(0)
    tool_name = data.get("tool_name") or ""
    tool_input = data.get("tool_input") or {}

    if tool_name == "Bash":
        command = tool_input.get("command") or ""
        if re.search(r"\.claude/", command) and not re.search(
            r"^\s*(cat|ls|head)\s+[^;|&]*\.claude/(skills|rules|agents)/", command
        ):
            deny(FORBIDDEN[0][1])
        if re.search(r"evals/gold", command):
            deny(FORBIDDEN[1][1])
        sys.exit(0)

    path = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
    if not path:
        sys.exit(0)
    root = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()
    abs_path = path if os.path.isabs(path) else os.path.join(root, path)
    rel = os.path.relpath(os.path.abspath(abs_path), os.path.abspath(root))
    rel_posix = rel.replace(os.sep, "/")
    for prefix, reason in FORBIDDEN:
        if rel_posix == prefix or rel_posix.startswith(prefix + "/"):
            deny(reason)
    sys.exit(0)


if __name__ == "__main__":
    main()
