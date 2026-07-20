#!/usr/bin/env python3
"""Fail-closed PreToolUse guard for an exact-SHA, read-only reviewer."""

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


def git(root: Path, *args: str, check: bool = True) -> tuple[int, str]:
    try:
        result = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=5, check=False)
    except OSError:
        deny("Cannot inspect reviewer Git state.")
    if check and result.returncode:
        deny("Reviewer Git state is unavailable or ambiguous.")
    return result.returncode, result.stdout.strip()


def context() -> tuple[str, dict, Path, Path]:
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, UnicodeDecodeError):
        deny("Malformed hook input.")
    if not isinstance(data, dict) or data.get("hook_event_name") != "PreToolUse":
        deny("Expected a PreToolUse hook event.")
    tool, value, cwd_raw = data.get("tool_name"), data.get("tool_input"), data.get("cwd")
    root_raw = os.environ.get("CLAUDE_PROJECT_DIR")
    if tool not in TOOLS or not isinstance(value, dict) or not isinstance(cwd_raw, str) or not cwd_raw or not root_raw:
        deny("Missing or invalid reviewer hook fields.")
    try:
        root, cwd = Path(root_raw).resolve(strict=True), Path(cwd_raw).resolve(strict=True)
        if not root.is_dir() or not cwd.is_dir():
            raise ValueError("root and CWD must be directories")
        cwd.relative_to(root)
    except (OSError, RuntimeError, ValueError):
        deny("Invalid reviewer project root or CWD.")
    return tool, value, root, cwd


def exact_detached_state(root: Path) -> None:
    expected = os.environ.get("ORBITMESH_REVIEW_HEAD_SHA", "")
    if not FULL_SHA.fullmatch(expected):
        deny("ORBITMESH_REVIEW_HEAD_SHA must contain the supplied full implementation SHA.")
    _, head = git(root, "rev-parse", "HEAD")
    symbolic_rc, _ = git(root, "symbolic-ref", "-q", "HEAD", check=False)
    if symbolic_rc == 0 or head != expected:
        deny("Reviewer must be detached at the exact supplied implementation SHA.")
    _, status = git(root, "status", "--porcelain", "--untracked-files=no")
    if status:
        deny("Reviewer worktree has tracked changes; review evidence is invalid.")


def tokens(command: object) -> list[str]:
    if not isinstance(command, str) or not command.strip() or SHELL_META.search(command):
        deny("Reviewer Bash accepts one catalogued command without shell control syntax.")
    try:
        parsed = shlex.split(command)
    except ValueError:
        deny("Reviewer command cannot be parsed safely.")
    if not parsed:
        deny("Reviewer command is empty.")
    if any(GLOB_META.search(part) for part in parsed):
        deny("Shell glob expansion is not allowed in reviewer commands.")
    return parsed


def safe_repo_target(root: Path, raw: str) -> bool:
    if not raw or raw.startswith(":") or GLOB_META.search(raw):
        return False
    try:
        target = (Path(raw) if Path(raw).is_absolute() else root / raw).resolve(strict=True)
        target.relative_to(root)
    except (OSError, RuntimeError, ValueError):
        return False
    restricted = [root / "evals/gold", root / "corpus", root / ".claude", root / "scripts/check_contract.py"]
    for boundary in restricted:
        try:
            target.relative_to(boundary)
            return False
        except ValueError:
            pass
        try:
            boundary.relative_to(target)
            return False
        except ValueError:
            pass
    return not any(part.startswith(".env") for part in target.relative_to(root).parts)


def safe_pytest_args(root: Path, args: list[str]) -> bool:
    value_options = {"-k", "-m", "--maxfail", "--tb"}
    safe_flags = {"-q", "-v", "-vv", "-x", "--disable-warnings", "--strict-markers", "--strict-config"}
    expect_value = False
    targets = []
    for arg in args:
        if expect_value:
            if not arg or GLOB_META.search(arg):
                return False
            expect_value = False
            continue
        if arg in value_options:
            expect_value = True
        elif arg in safe_flags or arg.startswith("--maxfail=") or arg.startswith("--tb="):
            continue
        elif arg.startswith("-") or not safe_repo_target(root, arg):
            return False
        else:
            targets.append(arg)
    return not expect_value and bool(targets)


def safe_unittest_args(root: Path, args: list[str]) -> bool:
    safe_flags = {"-v", "--verbose", "-q", "--quiet", "-f", "--failfast", "-b", "--buffer", "-c", "--catch"}
    targets = []
    for arg in args:
        if arg in safe_flags:
            continue
        if arg.startswith("-") or arg == "discover" or not safe_repo_target(root, arg):
            return False
        targets.append(arg)
    return bool(targets)


def safe_mypy_args(root: Path, args: list[str]) -> bool:
    safe_flags = {"--strict", "--no-incremental", "--no-error-summary", "--pretty", "--show-error-codes"}
    targets = []
    for arg in args:
        if arg.startswith("-") and arg not in safe_flags:
            return False
        if not arg.startswith("-"):
            if not safe_repo_target(root, arg):
                return False
            targets.append(arg)
    return "--no-incremental" in args and bool(targets)


def safe_ruff_args(root: Path, mode: str, args: list[str]) -> bool:
    allowed_flags = {"--no-cache", "--quiet", "--verbose"}
    if mode == "check":
        allowed_flags.add("--no-fix")
    elif mode == "format":
        allowed_flags.add("--check")
    else:
        return False
    if "--no-cache" not in args or (mode == "format" and "--check" not in args):
        return False
    paths = []
    for arg in args:
        if arg.startswith("-"):
            if arg not in allowed_flags:
                return False
        else:
            if not safe_repo_target(root, arg):
                return False
            paths.append(arg)
    return bool(paths)


def allowed(parts: list[str], root: Path) -> bool:
    if parts[0] == "git" and len(parts) >= 2:
        sub, args = parts[1], parts[2:]
        if sub == "status":
            return all(arg in {"--short", "--branch", "--porcelain", "--porcelain=v1", "--untracked-files=no"} for arg in args)
        if sub == "diff":
            safe_flags = {"--stat", "--name-only", "--name-status", "--check", "--cached", "--staged", "--exit-code", "--quiet", "--"}
            return all(arg in safe_flags or bool(re.fullmatch(r"[0-9a-f]{40}(?:\.{2,3}[0-9a-f]{40})?", arg)) or (not arg.startswith(("-", ":")) and not GLOB_META.search(arg) and not Path(arg).name.startswith(".env")) for arg in args)
        if sub == "log":
            return all(arg in {"--oneline", "--decorate", "--graph", "--all", "--no-decorate"} or bool(re.fullmatch(r"-n\d+|[0-9a-f]{4,40}", arg)) for arg in args)
        if sub == "show":
            return all(arg in {"--stat", "--name-only", "--name-status", "--format=fuller", "--format=oneline"} or bool(FULL_SHA.fullmatch(arg)) for arg in args)
        if sub == "rev-parse":
            return args in (["HEAD"], ["--show-toplevel"], ["--git-dir"])
        if sub == "ls-files":
            safe_flags = {"--cached", "--modified", "--others", "--exclude-standard", "--stage", "--error-unmatch", "--"}
            return all(arg in safe_flags or (not arg.startswith(("-", ":")) and not GLOB_META.search(arg) and not Path(arg).name.startswith(".env")) for arg in args)
        if sub == "blame":
            return len(args) == 1 and not args[0].startswith(("-", ":")) and not GLOB_META.search(args[0]) and not Path(args[0]).name.startswith(".env")
        return parts == ["git", "branch", "--show-current"]
    if parts in (["python3", ".claude/tests/test_guards.py"], ["python", ".claude/tests/test_guards.py"]):
        return True
    if parts[:3] in (["python3", "-m", "unittest"], ["python", "-m", "unittest"], ["python3", "-m", "pytest"], ["python", "-m", "pytest"]):
        return safe_pytest_args(root, parts[3:]) if parts[2] == "pytest" else safe_unittest_args(root, parts[3:])
    if parts[0] == "pytest":
        return safe_pytest_args(root, parts[1:])
    if parts in (["python3", "scripts/check_contract.py"], ["python", "scripts/check_contract.py"]):
        return True
    if parts[:2] in (["ruff", "check"], ["ruff", "format"]):
        return safe_ruff_args(root, parts[1], parts[2:])
    if parts[0] == "mypy":
        return safe_mypy_args(root, parts[1:])
    if parts[0] == "make" and len(parts) == 2 and parts[1] in {"test", "ingest", "chat"}:
        return True
    if parts == ["./scripts/chat.sh", "--jsonl"] or parts == ["./scripts/ingest.sh"]:
        return True
    if parts == ["shasum", "-a", "256", "-c", ".claude/checksums/protected.sha256"]:
        return True
    return False


def main() -> None:
    tool, value, root, cwd = context()
    if tool in {"Edit", "Write", "NotebookEdit"}:
        deny("Reviewer is read-only and cannot edit files.")
    if tool == "Agent":
        deny("Reviewer cannot invoke agents.")
    if cwd != root:
        deny("Reviewer Bash commands must run from the review worktree root.")
    exact_detached_state(root)
    if not allowed(tokens(value.get("command")), root):
        deny("Reviewer command is outside the read-only verification catalog.")


if __name__ == "__main__":
    main()
