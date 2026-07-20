#!/usr/bin/env python3
"""Fail-closed PreToolUse guard for the bootstrap coordinator."""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import NoReturn

TOOLS = {"Edit", "Write", "NotebookEdit", "Bash", "Agent"}
FULL_SHA = re.compile(r"^[0-9a-f]{40}$")
SHELL_META = re.compile(r"[\x00\r\n;&|<>`$(){}#~]")
GLOB_META = re.compile(r"[*?\[\]]")


def deny(reason: str) -> NoReturn:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}}, separators=(",", ":")))
    raise SystemExit(0)


def context() -> tuple[str, dict, Path, Path]:
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, UnicodeDecodeError):
        deny("Malformed hook input.")
    if not isinstance(data, dict) or data.get("hook_event_name") != "PreToolUse":
        deny("Expected a PreToolUse hook event.")
    tool, tool_input, cwd_raw = data.get("tool_name"), data.get("tool_input"), data.get("cwd")
    if tool not in TOOLS or not isinstance(tool_input, dict) or not isinstance(cwd_raw, str) or not cwd_raw:
        deny("Missing or invalid coordinator hook fields.")
    root_raw = os.environ.get("CLAUDE_PROJECT_DIR")
    try:
        if not root_raw:
            raise ValueError
        root, cwd = Path(root_raw).resolve(strict=True), Path(cwd_raw).resolve(strict=True)
        if not root.is_dir() or not cwd.is_dir():
            raise ValueError
        cwd.relative_to(root)
    except (OSError, RuntimeError, ValueError):
        deny("Invalid project root or coordinator CWD.")
    return tool, tool_input, root, cwd


def relative_path(tool: str, value: dict, root: Path, cwd: Path) -> str:
    key = "notebook_path" if tool == "NotebookEdit" else "file_path"
    raw = value.get(key)
    if not isinstance(raw, str) or not raw or "\x00" in raw:
        deny("Missing coordinator edit path.")
    try:
        target = (Path(raw) if Path(raw).is_absolute() else cwd / raw).resolve(strict=False)
        return target.relative_to(root).as_posix()
    except (OSError, RuntimeError, ValueError):
        deny("Coordinator edits must stay inside the project.")


def command_tokens(command: object) -> list[str]:
    if not isinstance(command, str) or not command.strip() or SHELL_META.search(command):
        deny("Coordinator Bash accepts one catalogued command without shell control syntax.")
    try:
        tokens = shlex.split(command)
    except ValueError:
        deny("Coordinator command cannot be parsed safely.")
    if not tokens:
        deny("Coordinator command is empty.")
    if any(GLOB_META.search(token) for token in tokens):
        deny("Coordinator command catalog does not allow shell glob expansion.")
    return tokens


def allow_bash(tokens: list[str]) -> bool:
    if len(tokens) < 2 or tokens[0] != "git":
        return False
    sub = tokens[1]
    args = tokens[2:]
    if sub == "status":
        return all(arg in {"--short", "--branch", "--porcelain", "--porcelain=v1", "--untracked-files=no"} for arg in args)
    if sub == "diff":
        safe_flags = {"--stat", "--name-only", "--name-status", "--check", "--cached", "--staged", "--exit-code", "--quiet", "--"}
        return all(arg in safe_flags or bool(re.fullmatch(r"[0-9a-f]{40}(?:\.{2,3}[0-9a-f]{40})?", arg)) or (not arg.startswith(("-", ":")) and not re.search(r"[*?\[\]]", arg) and not Path(arg).name.startswith(".env")) for arg in args)
    if sub == "log":
        safe_flags = {"--oneline", "--decorate", "--graph", "--all", "--no-decorate"}
        return all(arg in safe_flags or bool(re.fullmatch(r"-n\d+|[0-9a-f]{4,40}", arg)) for arg in args)
    if sub == "show":
        return all(arg in {"--stat", "--name-only", "--name-status", "--format=fuller", "--format=oneline"} or bool(FULL_SHA.fullmatch(arg)) for arg in args)
    if sub == "rev-parse":
        return args == ["HEAD"] or args == ["--show-toplevel"] or args == ["--git-dir"] or (len(args) == 2 and args[0] == "--verify" and bool(re.fullmatch(r"[0-9a-f]{40}\^\{commit\}", args[1])))
    if sub == "ls-files":
        safe_flags = {"--cached", "--modified", "--others", "--exclude-standard", "--stage", "--error-unmatch", "--"}
        return all(arg in safe_flags or (not arg.startswith(("-", ":")) and not re.search(r"[*?\[\]]", arg) and not Path(arg).name.startswith(".env")) for arg in args)
    if tokens == ["git", "branch", "--show-current"] or tokens == ["git", "worktree", "list", "--porcelain"]:
        return True
    if sub == "merge":
        return tokens == ["git", "merge", "--abort"] or (len(tokens) == 5 and tokens[2:4] == ["--no-ff", "--no-commit"] and bool(FULL_SHA.fullmatch(tokens[4])))
    if sub == "add":
        return len(tokens) == 3 and bool(re.fullmatch(r"docs/reviews/P-[A-Z0-9-]+\.md", tokens[2]))
    if sub == "commit":
        return len(tokens) == 4 and tokens[2] == "-m" and bool(tokens[3])
    return False


def writer_exists(root: Path) -> bool:
    try:
        result = subprocess.run(["git", "-C", str(root), "worktree", "list", "--porcelain"], capture_output=True, text=True, timeout=5, check=True)
    except (OSError, subprocess.SubprocessError):
        deny("Cannot inspect active worktrees.")
    return any(line.startswith("branch refs/heads/packet/") for line in result.stdout.splitlines())


def main() -> None:
    tool, value, root, cwd = context()
    if tool in {"Edit", "Write", "NotebookEdit"}:
        rel = relative_path(tool, value, root, cwd)
        allowed = rel in {"docs/requirements.md", "docs/decisions.md"} or rel.startswith("docs/packets/") or rel.startswith("docs/reviews/")
        if not allowed:
            deny("Coordinator edits are limited to requirements, decisions, packets, and review records.")
        return
    if tool == "Agent":
        if cwd != root:
            deny("Coordinator agent dispatch must run from the project root.")
        subagent_type = value.get("subagent_type")
        agent_type = value.get("agent_type")
        if subagent_type is not None and not isinstance(subagent_type, str):
            deny("Coordinator agent identity is missing or ambiguous.")
        if agent_type is not None and not isinstance(agent_type, str):
            deny("Coordinator agent identity is missing or ambiguous.")
        if subagent_type and agent_type and subagent_type != agent_type:
            deny("Coordinator agent identity is missing or ambiguous.")
        requested = subagent_type or agent_type
        if requested not in {"implementer", "reviewer"}:
            deny("Only bootstrap implementer and reviewer agents may be dispatched.")
        if requested == "implementer" and writer_exists(root):
            deny("A packet writer worktree is already active.")
        return
    if tool == "Bash":
        if cwd != root:
            deny("Coordinator Bash commands must run from the project root.")
        if not allow_bash(command_tokens(value.get("command"))):
            deny("Coordinator Bash command is outside the fixed inspection/integration catalog.")
        return
    deny("Unsupported coordinator tool.")


if __name__ == "__main__":
    main()
