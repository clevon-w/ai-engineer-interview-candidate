#!/usr/bin/env python3
"""PreToolUse guard for Read | Edit | Write | NotebookEdit.

Protects assignment-supplied immutables and secrets against the file tools:

  * deny reading or writing any ``.env*`` except ``.env.example``;
  * deny writing ``corpus/**``, ``scripts/check_contract.py``, and
    ``.claude/checksums/**``.

Reads of the corpus and contract checker are allowed; ordinary files are
allowed. Protection is decided on the *resolved* path (``os.path.realpath``),
so ``..`` traversal, symlink aliases, and an alternate CWD cannot smuggle a
write to a protected target, and the rules hold inside any git worktree.

Fail-closed: the hook DENIES when the JSON is malformed, the path field is
absent, the project root cannot be determined, or canonicalization fails.
A normal allow exits 0 with no output.
"""

from __future__ import annotations

import json
import os
import sys

EVENT = "PreToolUse"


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
        deny("protect_paths: could not read hook input; failing closed.")
    if not raw or not raw.strip():
        deny("protect_paths: empty hook input; failing closed.")
    try:
        data = json.loads(raw)
    except Exception:
        deny("protect_paths: malformed hook JSON; failing closed.")
    if not isinstance(data, dict):
        deny("protect_paths: hook input is not an object; failing closed.")
    return data


def realpath(p: str) -> str:
    try:
        return os.path.realpath(p)
    except Exception:
        deny("protect_paths: could not canonicalize a path; failing closed.")


def within(target: str, base: str) -> bool:
    try:
        return os.path.commonpath([target, base]) == base
    except ValueError:
        return False


def corpus_ancestor(rp: str) -> bool:
    """True if some ancestor dir named 'corpus' holds a manifest.json.

    Catches the supplied corpus reached from outside the project root (e.g.
    another worktree) or through a symlink.
    """
    p = rp
    while True:
        parent = os.path.dirname(p)
        if parent == p:
            return False
        if os.path.basename(parent) == "corpus" and os.path.isfile(
            os.path.join(parent, "manifest.json")
        ):
            return True
        p = parent


def is_secret_env(basename: str) -> bool:
    return basename.startswith(".env") and basename != ".env.example"


def main() -> None:
    data = load()

    tool = data.get("tool_name") or ""
    tool_input = data.get("tool_input")
    if not isinstance(tool_input, dict):
        deny("protect_paths: missing tool_input; failing closed.")

    path = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not isinstance(path, str) or not path.strip():
        deny("protect_paths: missing file path; failing closed.")

    root = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd")
    if not isinstance(root, str) or not root.strip():
        deny("protect_paths: project root undeterminable; failing closed.")

    cwd = data.get("cwd")
    base = cwd if isinstance(cwd, str) and cwd.strip() else root
    abs_path = path if os.path.isabs(path) else os.path.join(base, path)
    rp = realpath(abs_path)
    root_rp = realpath(root)
    basename = os.path.basename(rp)

    is_write = tool in ("Edit", "Write", "NotebookEdit")

    # Secrets: deny both read and write of every .env* except .env.example.
    if is_secret_env(basename):
        deny(
            ".env files hold the real API key and are protected. Reference "
            ".env.example instead; the app reads OPENROUTER_API_KEY from the "
            "environment at runtime."
        )

    if not is_write:
        allow()  # ordinary/corpus/contract reads are fine

    # Writes to protected targets, decided on the resolved path.
    if within(rp, os.path.join(root_rp, "corpus")) or corpus_ancestor(rp):
        deny(
            "The supplied corpus is protected and must never be modified. "
            "Updated-document test scenarios belong in tests/fixtures/."
        )

    if (
        within(rp, os.path.join(root_rp, ".claude", "checksums"))
        or "/.claude/checksums/" in rp
        or rp.endswith("/.claude/checksums")
    ):
        deny(
            ".claude/checksums/ records the pristine protected-file hashes and "
            "must never be edited by a tool."
        )

    if rp == os.path.join(root_rp, "scripts", "check_contract.py") or rp.endswith(
        "/scripts/check_contract.py"
    ):
        deny(
            "scripts/check_contract.py is the assignment contract checker and "
            "must never be modified. Fix the adapter, not the checker."
        )

    allow()


if __name__ == "__main__":
    main()
