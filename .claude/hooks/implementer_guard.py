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
SHELL_META = re.compile(r"[\x00\r\n;&|<>`$(){}#~]")
GLOB_META = re.compile(r"[*?\[\]]")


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
    if tool not in TOOLS or not isinstance(value, dict) or not isinstance(cwd_raw, str) or not cwd_raw or not root_raw:
        deny("Missing or invalid implementer hook fields.")
    try:
        root, cwd = Path(root_raw).resolve(strict=True), Path(cwd_raw).resolve(strict=True)
        if not root.is_dir() or not cwd.is_dir():
            raise ValueError("root and CWD must be directories")
        cwd.relative_to(root)
    except (OSError, RuntimeError, ValueError):
        deny("Invalid implementer project root or CWD.")
    return tool, value, root, cwd


def implementer_state(root: Path) -> None:
    branch = git(root, "branch", "--show-current")
    git_dir = Path(git(root, "rev-parse", "--git-dir")).resolve(strict=True)
    common_dir = Path(git(root, "rev-parse", "--git-common-dir")).resolve(strict=True)
    top_level = Path(git(root, "rev-parse", "--show-toplevel")).resolve(strict=True)
    linked_git_file = root / ".git"
    linked_layout = git_dir != common_dir and git_dir.parent == common_dir / "worktrees"
    if (
        not branch.startswith("packet/P-")
        or top_level != root
        or not linked_git_file.is_file()
        or not linked_layout
    ):
        deny("Implementers must run on a packet/P-* branch in a linked worktree.")


def file_path(tool: str, value: dict, root: Path, cwd: Path) -> str:
    key = "notebook_path" if tool == "NotebookEdit" else "file_path"
    raw = value.get(key)
    if not isinstance(raw, str) or not raw or "\x00" in raw:
        deny("Missing implementer file path.")
    try:
        candidate = Path(raw) if Path(raw).is_absolute() else cwd / raw
        target = candidate.resolve(strict=False)
        rel = target.relative_to(root).as_posix()
    except (OSError, RuntimeError, ValueError):
        deny("Implementer file access must stay inside its worktree.")
    basename = target.name
    lexical_env = tuple(part for part in candidate.parts if part.startswith(".env"))
    resolved_env = tuple(part for part in Path(rel).parts if part.startswith(".env"))
    if rel == "evals/gold" or rel.startswith("evals/gold/"):
        deny("Implementers cannot read or modify gold evaluations.")
    if lexical_env or resolved_env:
        readable_example = (
            tool == "Read"
            and lexical_env == (".env.example",)
            and resolved_env == (".env.example",)
            and candidate.name == target.name == ".env.example"
        )
        if readable_example:
            return rel
        deny("Implementers cannot access secret .env* files.")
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
    if any(GLOB_META.search(part) for part in parsed):
        deny("Shell glob and pathspec expansion is not allowed in implementer commands.")
    return parsed


def forbidden_runtime(items: list[str]) -> bool:
    for raw in items:
        normalized = raw.replace("\\", "/")
        if any(part.startswith(".env") for part in normalized.split("/")):
            return True
        if re.search(r"(^|[=/])evals/gold(?:/|$)", normalized):
            return True
    return False


def forbidden_stage(items: list[str]) -> bool:
    if forbidden_runtime(items):
        return True
    for raw in items:
        normalized = raw.replace("\\", "/")
        if re.search(r"(^|[=/])(corpus|\.claude)(?:/|$)|(^|[=/])scripts/check_contract\.py$", normalized):
            return True
    return False


def explicit_stage_paths(root: Path, args: list[str]) -> bool:
    if not args:
        return False
    for raw in args:
        if raw.startswith("-") or raw.startswith(":") or GLOB_META.search(raw):
            return False
        try:
            target = (root / raw).resolve(strict=True)
            rel = target.relative_to(root).as_posix()
        except (OSError, RuntimeError, ValueError):
            return False
        if target.is_dir() or forbidden_stage([rel]):
            return False
    return True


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
    return bool(targets)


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


def allowed_command(parts: list[str], root: Path) -> bool:
    if parts[0] == "git" and len(parts) >= 2:
        sub = parts[1]
        args = parts[2:]
        if sub == "status":
            return all(arg in {"--short", "--branch", "--porcelain", "--porcelain=v1", "--untracked-files=no"} for arg in args)
        if sub == "diff":
            safe_flags = {"--stat", "--name-only", "--name-status", "--check", "--cached", "--staged", "--exit-code", "--quiet", "--"}
            valid = all(arg in safe_flags or (not arg.startswith(("-", ":")) and safe_repo_target(root, arg)) for arg in args)
            content_suppressed = any(arg in {"--stat", "--name-only", "--name-status", "--check", "--quiet"} for arg in args)
            explicit_paths = "--" in args and any(safe_repo_target(root, arg) for arg in args[args.index("--") + 1 :])
            return valid and (content_suppressed or explicit_paths)
        if sub == "log":
            return all(arg in {"--oneline", "--decorate", "--graph", "--all", "--no-decorate"} or bool(re.fullmatch(r"-n\d+|[0-9a-f]{4,40}", arg)) for arg in args)
        if sub == "show":
            return False
        if sub == "rev-parse":
            return args in (["HEAD"], ["--show-toplevel"], ["--git-dir"])
        if sub == "ls-files":
            safe_flags = {"--cached", "--modified", "--others", "--exclude-standard", "--stage", "--error-unmatch", "--"}
            return all(arg in safe_flags or (not arg.startswith(("-", ":")) and safe_repo_target(root, arg)) for arg in args)
        if sub == "blame":
            return len(args) == 1 and not args[0].startswith(("-", ":")) and safe_repo_target(root, args[0])
        if sub == "branch" and parts == ["git", "branch", "--show-current"]:
            return True
        if sub == "add":
            return explicit_stage_paths(root, parts[2:])
        if sub == "commit":
            return len(parts) == 4 and parts[2] == "-m"
        return False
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
    if tool == "Agent":
        deny("Implementers cannot invoke nested agents.")
    if tool in {"Read", "Edit", "Write", "NotebookEdit"}:
        implementer_state(root)
        file_path(tool, value, root, cwd)
        return
    if cwd != root:
        deny("Implementer Bash commands must run from the worktree root.")
    implementer_state(root)
    parts = tokens(value.get("command"))
    if forbidden_runtime(parts) or not allowed_command(parts, root):
        deny("Implementer command is outside the offline packet command catalog.")


if __name__ == "__main__":
    main()
