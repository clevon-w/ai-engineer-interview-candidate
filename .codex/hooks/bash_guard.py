#!/usr/bin/env python3
"""PreToolUse guard for Bash. Deterministic project protections.

Layered defence (see docs/decisions.md ADR-001):
 1. settings.json permissions  — first line for file tools and known commands
 2. this guard                 — Bash side effects: protected-path mutation,
                                 secret reads, main-branch commit/merge gate,
                                 staged-content inspection at commit time
 3. verify_protected.sh        — checksum backstop at Stop/SubagentStop
 4. CI checksum job            — catches changes made outside Claude entirely

Pattern checks here are deliberately conservative: a rare false deny with a
clear reason is acceptable; a silent corpus mutation is not.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys

PROTECTED = r"(?:\bcorpus\b|scripts/check_contract\.py|\.claude/checksums)"
ENV_FILE = r"(?<![\w.])\.env\b(?!\.example)"

SAFE_GIT = re.compile(
    r"^\s*git\s+(-C\s+\S+\s+)?"
    r"(status|log|show|diff|restore|checkout|stash|rev-parse|branch|fetch|remote|"
    r"worktree|ls-files|blame|grep|describe|tag)\b"
)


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


def git(cwd: str, *args: str) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", cwd, *args], capture_output=True, text=True, timeout=10
        )
        return result.stdout.strip()
    except Exception:
        return ""


def check_protected_mutation(seg: str) -> None:
    if not re.search(PROTECTED, seg):
        return
    if SAFE_GIT.match(seg):
        return  # git restore/checkout etc. reinstate the committed pristine state
    reason = (
        "Refusing to modify protected assignment files (corpus/, scripts/check_contract.py, "
        ".claude/checksums/). They must remain pristine; updated-document test scenarios "
        "belong in tests/fixtures/."
    )
    # command whose first word is a mutating tool
    if re.search(r"^\s*(sudo\s+)?(rm|mv|cp|tee|truncate|dd|chmod|chown|ln|install|rsync)\b", seg):
        deny(reason)
    # redirection into a protected path
    if re.search(r"(?:>|>>)\s*[\"']?\S*" + PROTECTED, seg):
        deny(reason)
    # tee anywhere in the segment writing a protected path
    if re.search(r"\btee\b[^|;&]*" + PROTECTED, seg):
        deny(reason)
    # in-place editors
    if re.search(r"\b(sed|perl|gawk)\s+(-[^\s]*i)", seg):
        deny(reason)
    # mutating tools buried in wrappers (bash -c, xargs, find -exec)
    if re.search(r"\b(rm|mv|truncate|dd)\s+(-[a-zA-Z]+\s+)*[\"']?\S*" + PROTECTED, seg):
        deny(reason)
    if re.search(r"\bfind\b[^|;&]*" + PROTECTED + r"[^|;&]*(-delete|-exec)", seg):
        deny(reason)


def check_env_secrets(seg: str) -> None:
    if re.search(ENV_FILE, seg):
        if re.search(
            r"^\s*(cat|bat|head|tail|less|more|grep|rg|awk|sed|cut|sort|uniq|strings|"
            r"xxd|od|base64|source|\.)(\s|$)",
            seg,
        ) or re.search(r"\bopen\(\s*['\"][^'\"]*\.env", seg):
            deny(
                "Reading .env is not allowed: it holds the real API key. Reference "
                ".env.example; the app reads OPENROUTER_API_KEY from the environment at runtime."
            )
        if re.search(r"(?:>|>>)\s*[\"']?\S*\.env\b(?!\.example)", seg):
            deny("Writing to .env is not allowed. Ask the user to manage real keys.")
    if re.search(r"\b(printenv|echo|printf)\b[^|;&]*OPENROUTER_API_KEY", seg) or re.search(
        r"\benv\b\s*\|\s*(grep|rg)\b", seg
    ):
        deny("Do not print secret environment variables.")


def check_git_add(seg: str) -> None:
    if re.search(r"\bgit\s+(-C\s+\S+\s+)?add\b", seg) and (
        re.search(PROTECTED, seg) or re.search(ENV_FILE, seg)
    ):
        deny(
            "Refusing to stage protected or secret files (corpus/, "
            "scripts/check_contract.py, .env)."
        )


def merge_target(command: str) -> str | None:
    match = re.search(r"\bgit\s+(?:-C\s+\S+\s+)?merge\s+(.*)", command)
    if not match:
        return None
    try:
        tokens = shlex.split(match.group(1))
    except ValueError:
        tokens = match.group(1).split()
    takes_value = {"-m", "--message", "-F", "--file", "-s", "--strategy", "-X", "--strategy-option"}
    skip = False
    for token in tokens:
        if skip:
            skip = False
            continue
        if token in takes_value:
            skip = True
            continue
        if token == "--" or token.startswith("-"):
            continue
        return token
    return None


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError:
        sys.exit(0)
    command = (data.get("tool_input") or {}).get("command") or ""
    cwd = data.get("cwd") or os.getcwd()
    project_dir = os.environ.get("CLAUDE_PROJECT_DIR") or cwd

    if re.search(r"\bgit\s+push\b[^\n;|&]*(\s--force(-with-lease)?\b|\s-f\b)", command):
        deny("Force-push is not allowed in this project.")

    has_commit = re.search(r"\bgit\s+(-C\s+\S+\s+)?commit\b", command)
    has_add = re.search(r"\bgit\s+(-C\s+\S+\s+)?add\b", command)
    has_merge = re.search(r"\bgit\s+(-C\s+\S+\s+)?merge\b", command)

    if has_add and has_commit:
        deny(
            "Stage and commit in separate commands so staged content can be verified "
            "before the commit runs."
        )

    for seg in re.split(r"&&|\|\||;|\n", command):
        seg = seg.strip()
        if not seg:
            continue
        check_protected_mutation(seg)
        check_env_secrets(seg)
        check_git_add(seg)

    if has_commit or has_merge:
        branch = git(cwd, "branch", "--show-current")
        if branch in ("main", "master"):
            if has_commit:
                deny(
                    "Direct commits on main are not allowed. Work on a packet branch "
                    "(packet/P-xx-slug or harness/*); main only advances via gated merges."
                )
            target = merge_target(command)
            if not target:
                deny("Could not identify the merge target; merge explicitly: git merge --no-ff <branch>.")
            sha = git(cwd, "rev-parse", target)
            token_path = os.path.join(
                project_dir, ".claude", "approvals", target.replace("/", "--") + ".approved"
            )
            token = ""
            if os.path.exists(token_path):
                with open(token_path) as fh:
                    token = fh.read().strip()
            if not sha or token != sha:
                deny(
                    f"Merge gate: no valid approval token for '{target}' "
                    f"(head {sha[:12] if sha else 'unknown'}). A reviewer must APPROVE this exact "
                    f"SHA; the coordinator then writes .claude/approvals/"
                    f"{target.replace('/', '--')}.approved containing it. If the branch moved "
                    "after approval, it must be re-reviewed."
                )

    if has_commit:
        staged = git(cwd, "diff", "--cached", "--name-only")
        bad = [
            f
            for f in staged.splitlines()
            if f.startswith("corpus/")
            or f == "scripts/check_contract.py"
            or (os.path.basename(f).startswith(".env") and os.path.basename(f) != ".env.example")
        ]
        if bad:
            deny(
                "Refusing to commit protected/secret files: "
                + ", ".join(bad)
                + ". Unstage them (git restore --staged <path>) and restore any modification."
            )
        diff = git(cwd, "diff", "--cached")
        if re.search(r"sk-or-v1-[A-Za-z0-9]{10,}", diff) or re.search(
            r"OPENROUTER_API_KEY\s*=\s*['\"]?[A-Za-z0-9_\-]{8,}", diff
        ):
            deny("Staged changes appear to contain an API key. Remove the secret before committing.")

    sys.exit(0)


if __name__ == "__main__":
    main()
