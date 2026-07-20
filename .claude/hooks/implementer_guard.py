#!/usr/bin/env python3
"""Fail-closed PreToolUse guard for a packet implementer."""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import NoReturn

TOOLS = {"Read", "Edit", "Write", "NotebookEdit", "Bash", "Agent"}
WRITE_TOOLS = {"Edit", "Write", "NotebookEdit"}
SHELL_META = re.compile(r"[\n;&|<>`]|\$\(|\$\{")


def deny(reason: str) -> NoReturn:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}}, separators=(",", ":")))
    raise SystemExit(0)


def git(root: Path, *args: str, check: bool = True) -> str:
    try:
        result = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=5, check=check)
    except (OSError, subprocess.SubprocessError):
        deny("Cannot validate implementer Git/worktree state.")
    return result.stdout.strip()


def context() -> tuple[str, dict, Path, Path]:
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, UnicodeDecodeError):
        deny("Malformed hook input.")
    if not isinstance(data, dict) or data.get("hook_event_name") != "PreToolUse":
        deny("Expected a PreToolUse hook event.")
    tool, value, cwd_raw = data.get("tool_name"), data.get("tool_input"), data.get("cwd")
    root_raw = os.environ.get("CLAUDE_PROJECT_DIR")
    if tool not in TOOLS or not isinstance(value, dict) or not isinstance(cwd_raw, str) or not root_raw:
        deny("Missing or invalid implementer hook fields.")
    try:
        root, cwd = Path(root_raw).resolve(strict=True), Path(cwd_raw).resolve(strict=True)
        cwd.relative_to(root)
    except (OSError, RuntimeError, ValueError):
        deny("Invalid implementer project root or CWD.")
    return tool, value, root, cwd


def implementer_state(root: Path) -> None:
    branch = git(root, "branch", "--show-current")
    git_dir = Path(git(root, "rev-parse", "--git-dir")).resolve(strict=False).as_posix()
    if not branch.startswith("packet/P-") or "/worktrees/" not in git_dir:
        deny("Implementers must run on a packet/P-* branch in a linked worktree.")


def file_path(tool: str, value: dict, root: Path, cwd: Path) -> str:
    key = "notebook_path" if tool == "NotebookEdit" else "file_path"
    raw = value.get(key)
    if not isinstance(raw, str) or not raw or "\x00" in raw:
        deny("Missing implementer file path.")
    try:
        target = (Path(raw) if Path(raw).is_absolute() else cwd / raw).resolve(strict=False)
        rel = target.relative_to(root).as_posix()
    except (OSError, RuntimeError, ValueError):
        deny("Implementer file access must stay inside its worktree.")
    basename = target.name
    if basename.startswith(".env") and basename != ".env.example":
        deny("Implementers cannot access secret .env* files.")
    if rel == "evals/gold" or rel.startswith("evals/gold/"):
        deny("Implementers cannot read or modify gold evaluations.")
    if tool in WRITE_TOOLS and (rel == ".claude" or rel.startswith(".claude/") or rel == "scripts/check_contract.py" or rel == "corpus" or rel.startswith("corpus/") or basename.startswith(".env")):
        deny("Implementers cannot modify harness, protected, or secret paths.")
    return rel


def tokens(command: object) -> list[str]:
    if not isinstance(command, str) or not command.strip() or SHELL_META.search(command):
        deny("Implementer Bash accepts one catalogued command without shell control syntax.")
    try:
        parsed = shlex.split(command)
    except ValueError:
        deny("Implementer command cannot be parsed safely.")
    if not parsed:
        deny("Implementer command is empty.")
    return parsed


def forbidden_runtime(items: list[str]) -> bool:
    joined = " ".join(items)
    return bool(re.search(r"(^|/)(\.env[^/ ]*|evals/gold)(/|$)", joined))


def forbidden_stage(items: list[str]) -> bool:
    joined = " ".join(items)
    return forbidden_runtime(items) or bool(
        re.search(r"(^|/)(corpus|\.claude)(/|$)|(^|/)scripts/check_contract\.py$", joined)
    )


def allowed_command(parts: list[str]) -> bool:
    if parts[0] == "git" and len(parts) >= 2:
        sub = parts[1]
        args = parts[2:]
        if sub == "status":
            return all(arg in {"--short", "--branch", "--porcelain", "--porcelain=v1", "--untracked-files=no"} for arg in args)
        if sub == "diff":
            safe_flags = {"--stat", "--name-only", "--name-status", "--check", "--cached", "--staged", "--exit-code", "--quiet", "--"}
            return all(arg in safe_flags or bool(re.fullmatch(r"[0-9a-f]{40}(?:\.{2,3}[0-9a-f]{40})?", arg)) or (not arg.startswith("-") and not forbidden_stage([arg])) for arg in args)
        if sub == "log":
            return all(arg in {"--oneline", "--decorate", "--graph", "--all", "--no-decorate"} or bool(re.fullmatch(r"-n\d+|[0-9a-f]{4,40}", arg)) for arg in args)
        if sub == "show":
            return all(arg in {"--stat", "--name-only", "--name-status", "--format=fuller", "--format=oneline"} or bool(re.fullmatch(r"[0-9a-f]{40}", arg)) for arg in args)
        if sub == "rev-parse":
            return args in (["HEAD"], ["--show-toplevel"], ["--git-dir"])
        if sub == "ls-files":
            safe_flags = {"--cached", "--modified", "--others", "--exclude-standard", "--stage", "--error-unmatch", "--"}
            return all(arg in safe_flags or (not arg.startswith("-") and not forbidden_stage([arg])) for arg in args)
        if sub == "blame":
            return len(args) == 1 and not args[0].startswith("-") and not forbidden_stage(args)
        if sub == "branch" and parts == ["git", "branch", "--show-current"]:
            return True
        if sub == "add":
            return len(parts) >= 3 and not any(x in {"-A", "--all", "."} for x in parts[2:]) and not forbidden_stage(parts[2:])
        if sub == "commit":
            return len(parts) >= 4 and parts[2] == "-m" and "--no-verify" not in parts
        return False
    if parts in (["python3", ".claude/tests/test_guards.py"], ["python", ".claude/tests/test_guards.py"]):
        return True
    if parts[:3] in (["python3", "-m", "unittest"], ["python", "-m", "unittest"], ["python3", "-m", "pytest"], ["python", "-m", "pytest"]):
        return not forbidden_runtime(parts[3:])
    if parts[0] == "pytest":
        return not forbidden_runtime(parts[1:])
    if parts in (["python3", "scripts/check_contract.py"], ["python", "scripts/check_contract.py"]):
        return True
    if parts[:2] == ["ruff", "check"]:
        return not any(arg == "--fix" or arg.startswith("--output-file") for arg in parts[2:])
    if parts[:2] == ["ruff", "format"]:
        return "--check" in parts[2:]
    if parts[0] == "mypy":
        return not any(arg.startswith("--junit-xml") for arg in parts[1:])
    if parts[0] == "make" and len(parts) == 2 and parts[1] in {"test", "ingest", "chat"}:
        return True
    if parts == ["./scripts/chat.sh", "--jsonl"] or parts == ["./scripts/ingest.sh"]:
        return True
    if parts == ["shasum", "-a", "256", "-c", ".claude/checksums/protected.sha256"]:
        return True
    return False


def main() -> None:
    tool, value, root, cwd = context()
    if tool == "Agent":
        deny("Implementers cannot invoke nested agents.")
    if tool in {"Read", "Edit", "Write", "NotebookEdit"}:
        implementer_state(root)
        file_path(tool, value, root, cwd)
        return
    implementer_state(root)
    parts = tokens(value.get("command"))
    if forbidden_runtime(parts) or not allowed_command(parts):
        deny("Implementer command is outside the offline packet command catalog.")


if __name__ == "__main__":
    main()
