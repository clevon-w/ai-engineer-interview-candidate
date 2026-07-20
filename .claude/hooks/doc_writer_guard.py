#!/usr/bin/env python3
"""Agent-scoped PreToolUse guard for the doc-writer subagent.

Doc-writer may only write under docs/ and README.md. Registered in the
doc-writer agent frontmatter for Edit|Write|NotebookEdit.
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
    rel = os.path.relpath(os.path.abspath(abs_path), os.path.abspath(root))
    rel_posix = rel.replace(os.sep, "/")
    if rel_posix == "README.md" or rel_posix.startswith("docs/"):
        sys.exit(0)
    deny(
        f"doc-writer may only write docs/** and README.md (attempted: {rel_posix}). "
        "Code changes go through implementer packets."
    )


if __name__ == "__main__":
    main()
