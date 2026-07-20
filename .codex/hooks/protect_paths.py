#!/usr/bin/env python3
"""PreToolUse guard for Edit|Write|NotebookEdit.

Denies file-tool writes to assignment-supplied files that must never change:
corpus/, scripts/check_contract.py, .claude/checksums/, and .env* secrets
(.env.example excluded). Bash-based writes are covered by bash_guard.py and
the checksum backstop in verify_protected.sh.
"""

from __future__ import annotations

import json
import os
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


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError:
        sys.exit(0)

    tool_input = data.get("tool_input") or {}
    path = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
    if not path:
        sys.exit(0)

    root = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or os.getcwd()
    abs_path = path if os.path.isabs(path) else os.path.join(root, path)
    abs_path = os.path.abspath(abs_path)
    rel = os.path.relpath(abs_path, os.path.abspath(root))

    basename = os.path.basename(abs_path)
    if basename.startswith(".env") and basename != ".env.example":
        deny(
            ".env files are protected: they hold the real API key. "
            "Reference .env.example instead; ask the user to manage real keys."
        )

    # Catch corpus dirs reached from outside the project root (e.g. another
    # worktree): any path segment 'corpus' whose dir holds a manifest.json.
    parts = rel.split(os.sep)
    if rel.startswith(".."):
        p = abs_path
        while p != os.path.dirname(p):
            parent = os.path.dirname(p)
            if os.path.basename(parent) == "corpus" and os.path.exists(
                os.path.join(parent, "manifest.json")
            ):
                deny("The assignment corpus is protected and must never be modified.")
            p = parent
        if basename == "check_contract.py":
            deny("scripts/check_contract.py is assignment-supplied and must never be modified.")
        sys.exit(0)

    protected_prefixes = ("corpus", ".claude/checksums")
    protected_files = ("scripts/check_contract.py",)
    rel_posix = "/".join(parts)
    for prefix in protected_prefixes:
        if rel_posix == prefix or rel_posix.startswith(prefix + "/"):
            deny(
                f"'{rel_posix}' is protected. The supplied corpus and recorded checksums must "
                "never change; updated-document test scenarios belong in tests/fixtures/."
            )
    if rel_posix in protected_files:
        deny(
            "scripts/check_contract.py is the assignment's contract checker and must never be "
            "modified. Fix the adapter, not the checker."
        )

    sys.exit(0)


if __name__ == "__main__":
    main()
