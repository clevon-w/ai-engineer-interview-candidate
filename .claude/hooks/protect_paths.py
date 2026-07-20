#!/usr/bin/env python3
"""Fail-closed PreToolUse guard for protected and secret file paths."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import NoReturn

FILE_TOOLS = {"Read", "Edit", "Write", "NotebookEdit"}
WRITE_TOOLS = {"Edit", "Write", "NotebookEdit"}


def deny(reason: str) -> NoReturn:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}}, separators=(",", ":")))
    raise SystemExit(0)


def load_input() -> tuple[dict, str, dict, Path, Path]:
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, UnicodeDecodeError):
        deny("Malformed hook input.")
    if not isinstance(data, dict) or data.get("hook_event_name") != "PreToolUse":
        deny("Expected a PreToolUse hook event.")
    tool = data.get("tool_name")
    tool_input = data.get("tool_input")
    cwd_value = data.get("cwd")
    if tool not in FILE_TOOLS or not isinstance(tool_input, dict) or not isinstance(cwd_value, str) or not cwd_value:
        deny("Missing or invalid hook fields.")
    root_value = os.environ.get("CLAUDE_PROJECT_DIR")
    if not root_value:
        deny("CLAUDE_PROJECT_DIR is required.")
    try:
        root = Path(root_value).resolve(strict=True)
        cwd = Path(cwd_value).resolve(strict=True)
        if not root.is_dir() or not cwd.is_dir():
            raise ValueError("root and CWD must be directories")
        cwd.relative_to(root)
    except (OSError, RuntimeError, ValueError):
        deny("Project root or invocation CWD is invalid or outside the project.")
    return data, tool, tool_input, root, cwd


def resolve_target(tool: str, tool_input: dict, root: Path, cwd: Path) -> tuple[Path, Path, tuple[str, ...]]:
    key = "notebook_path" if tool == "NotebookEdit" else "file_path"
    raw = tool_input.get(key)
    if not isinstance(raw, str) or not raw or "\x00" in raw:
        deny("The tool path is missing or invalid.")
    try:
        candidate = Path(raw) if Path(raw).is_absolute() else cwd / raw
        target = candidate.resolve(strict=False)
        relative = target.relative_to(root)
    except (OSError, RuntimeError, ValueError):
        deny("The tool path cannot be resolved safely inside the project.")
    return candidate, target, relative.parts


def env_components(parts: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(part for part in parts if part.startswith(".env"))


def main() -> None:
    _, tool, tool_input, root, cwd = load_input()
    candidate, target, parts = resolve_target(tool, tool_input, root, cwd)
    is_write = tool in WRITE_TOOLS
    lexical_env = env_components(candidate.parts)
    resolved_env = env_components(parts)

    if lexical_env or resolved_env:
        lexical_example = lexical_env == (".env.example",) and candidate.name == ".env.example"
        resolved_example = resolved_env == (".env.example",) and target.name == ".env.example"
        if lexical_example and resolved_example and not is_write:
            return
        deny("Secret .env* files are not accessible; only .env.example may be read.")

    rel = "/".join(parts)
    protected_write = (
        bool(parts and parts[0] == "corpus")
        or rel == "scripts/check_contract.py"
        or rel == ".claude/checksums"
        or rel.startswith(".claude/checksums/")
    )
    if is_write and protected_write:
        deny(f"Protected path '{rel}' cannot be modified.")


if __name__ == "__main__":
    main()
