#!/usr/bin/env python3
"""PreToolUse guard for Bash — universal Git, protected-path, and secret rules.

This is the Bash-side backstop that applies to every role (main session and
subagents). It is intentionally *not* a general shell sandbox: role guards
(coordinator/implementer/reviewer) provide the command catalogue and the OS
sandbox provides isolation. Here we deny only deterministic, high-consequence
Bash side effects:

  * force push, destructive clean, hard reset, branch/worktree force-deletion,
    and ref rewriting;
  * cherry-pick / rebase / revert / direct commit on ``main``;
  * staging or mutating protected files (corpus, contract checker, checksums)
    or ``.env`` secrets, and printing secret environment variables;
  * any ``git merge`` that is not the sanctioned exact-SHA integration form.

Integration gate (replaces opaque approval tokens with a human-readable review
record, per HARNESS_SPEC 13 & 15):

  * ``git merge`` (other than ``--abort``) must be ``--no-ff --no-commit`` onto
    ``main`` with a full 40-hex commit SHA as the target;
  * the finalize ``git commit`` on ``main`` requires an in-progress merge whose
    ``MERGE_HEAD`` matches an APPROVE review record staged under
    ``docs/reviews/``, whose ``base_sha`` equals current ``HEAD``, and whose
    merge tree differs from the reviewed commit only by that review record.

Fail-closed: DENY on malformed input, an unparseable command, unreadable repo
state, ambiguous branch/merge state, or non-full SHAs. A normal allow exits 0.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys

EVENT = "PreToolUse"

PROTECTED = r"(?:\bcorpus\b|scripts/check_contract\.py|\.claude/checksums)"
ENV_FILE = r"(?<![\w.])\.env\b(?!\.example)"
FULL_SHA = re.compile(r"^[0-9a-f]{40}$")

MUTATORS = r"(rm|mv|cp|tee|truncate|dd|chmod|chown|ln|install|rsync)"

# The key-shape fragments are assembled at runtime so this detector's *source*
# does not itself look like a leaked key to secret scanners. It matches a key;
# it does not contain one.
_OPENROUTER_KEY_RE = re.compile("sk-" + "or-" + "v1-" + r"[A-Za-z0-9]{10,}")
_KEY_ASSIGN_RE = re.compile("OPENROUTER_API_KEY" + r"\s*=\s*['\"]?[A-Za-z0-9_\-]{8,}")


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
        deny("git_guard: could not read hook input; failing closed.")
    if not raw or not raw.strip():
        deny("git_guard: empty hook input; failing closed.")
    try:
        data = json.loads(raw)
    except Exception:
        deny("git_guard: malformed hook JSON; failing closed.")
    if not isinstance(data, dict):
        deny("git_guard: hook input is not an object; failing closed.")
    return data


def git(cwd: str, *args: str) -> tuple[int, str]:
    try:
        r = subprocess.run(
            ["git", "-C", cwd, *args],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return r.returncode, r.stdout.strip()
    except Exception:
        return 1, ""


def current_branch(cwd: str) -> str | None:
    code, out = git(cwd, "branch", "--show-current")
    if code != 0:
        return None  # caller decides whether this is fatal
    return out  # "" means detached HEAD


def frontmatter_field(text: str, key: str) -> str | None:
    m = re.search(rf"(?m)^\s*{re.escape(key)}\s*:\s*(.+?)\s*$", text)
    return m.group(1).strip() if m else None


# --- universal destructive-Git denials -----------------------------------


def check_destructive_git(command: str) -> None:
    if re.search(r"\bgit\s+push\b[^\n;|&]*(--force(-with-lease)?\b|\s-f\b)", command):
        deny("Force push is not allowed in this project.")
    if re.search(r"\bgit\s+(-C\s+\S+\s+)?clean\b[^\n;|&]*-[a-zA-Z]*[fdx]", command):
        deny("git clean (force/dir/ignored) is destructive and not allowed.")
    if re.search(r"\bgit\s+(-C\s+\S+\s+)?reset\b[^\n;|&]*--hard", command):
        deny("git reset --hard discards work and is not allowed.")
    if re.search(
        r"\bgit\s+(-C\s+\S+\s+)?branch\b[^\n;|&]*(-D\b|--delete\s+--force|-d\s+--force|--force\s+--delete)",
        command,
    ):
        deny("Force-deleting branches is not allowed.")
    if re.search(
        r"\bgit\s+(-C\s+\S+\s+)?worktree\s+remove\b[^\n;|&]*(--force|\s-f\b)", command
    ):
        deny("Force-removing a worktree is not allowed.")
    if re.search(r"\bgit\s+(-C\s+\S+\s+)?update-ref\b", command):
        deny("git update-ref rewrites refs directly and is not allowed.")


# --- per-segment protected/secret denials ---------------------------------


def _protected_reason() -> str:
    return (
        "Refusing to modify protected files (corpus/, scripts/check_contract.py, "
        ".claude/checksums/). They must stay pristine; updated-document scenarios "
        "belong in tests/fixtures/."
    )


def check_segment(seg: str) -> None:
    # secret reads / prints
    if re.search(ENV_FILE, seg):
        if re.search(
            r"^\s*(cat|bat|head|tail|less|more|grep|rg|awk|sed|cut|sort|uniq|"
            r"strings|xxd|od|base64|source|\.)(\s|$)",
            seg,
        ) or re.search(r"\bopen\(\s*['\"][^'\"]*\.env", seg):
            deny(
                "Reading .env is not allowed: it holds the real API key. Use "
                ".env.example; the app reads the key from the environment."
            )
        if re.search(r"(?:>|>>)\s*[\"']?\S*\.env\b(?!\.example)", seg):
            deny("Writing to .env is not allowed. Ask the user to manage real keys.")
    if re.search(r"\b(printenv|echo|printf)\b[^|;&]*OPENROUTER_API_KEY", seg) or re.search(
        r"\benv\b\s*\|\s*(grep|rg)\b", seg
    ):
        deny("Do not print secret environment variables.")

    # protected-path mutation
    if re.search(PROTECTED, seg):
        if re.search(r"^\s*git\b", seg):
            return  # git staging handled separately; read-only git is fine
        if re.search(r"^\s*(sudo\s+)?" + MUTATORS + r"\b", seg):
            deny(_protected_reason())
        if re.search(r"(?:>|>>)\s*[\"']?\S*" + PROTECTED, seg):
            deny(_protected_reason())
        if re.search(r"\btee\b[^|;&]*" + PROTECTED, seg):
            deny(_protected_reason())
        if re.search(r"\b(sed|perl|gawk|awk)\s+-[^\s]*i", seg):
            deny(_protected_reason())
        if re.search(r"\bfind\b[^|;&]*" + PROTECTED + r"[^|;&]*(-delete|-exec)", seg):
            deny(_protected_reason())


def check_staging(command: str) -> None:
    if re.search(r"\bgit\s+(-C\s+\S+\s+)?add\b", command) and (
        re.search(PROTECTED, command) or re.search(ENV_FILE, command)
    ):
        deny(
            "Refusing to stage protected or secret files (corpus/, "
            "scripts/check_contract.py, .claude/checksums/, .env)."
        )


# --- merge integration gate -----------------------------------------------


def merge_target(command: str) -> str | None:
    m = re.search(r"\bgit\s+(?:-C\s+\S+\s+)?merge\s+(.*)", command)
    if not m:
        return None
    try:
        tokens = shlex.split(m.group(1))
    except ValueError:
        tokens = m.group(1).split()
    takes_value = {"-m", "--message", "-F", "--file", "-s", "--strategy", "-X", "--strategy-option"}
    skip = False
    for tok in tokens:
        if skip:
            skip = False
            continue
        if tok in takes_value:
            skip = True
            continue
        if tok == "--" or tok.startswith("-"):
            continue
        return tok
    return None


def check_merge(command: str, cwd: str) -> None:
    if re.search(r"\bgit\s+(-C\s+\S+\s+)?merge\s+--abort\b", command):
        return  # aborting a conflicted merge is always allowed
    if not re.search(r"\bgit\s+(-C\s+\S+\s+)?merge\b", command):
        return

    branch = current_branch(cwd)
    if branch is None:
        deny("git_guard: cannot read current branch for a merge; failing closed.")
    if branch not in ("main", "master"):
        deny("Integration merges run only on main. Do not merge on a packet branch.")
    if not re.search(r"--no-ff\b", command) or not re.search(r"--no-commit\b", command):
        deny("Integration requires: git merge --no-ff --no-commit <full-sha>.")

    target = merge_target(command)
    if not target:
        deny("Could not identify the merge target; merge the exact full SHA.")
    if not FULL_SHA.match(target):
        deny(
            "Merge the reviewed commit by its full 40-hex SHA, never a branch "
            "name (a branch can move after approval)."
        )
    code, _ = git(cwd, "cat-file", "-e", target + "^{commit}")
    if code != 0:
        deny("Merge target is not a valid commit in this repository; failing closed.")


def check_commit(command: str, cwd: str) -> None:
    if not re.search(r"\bgit\s+(-C\s+\S+\s+)?commit\b", command):
        return

    # staged protected/secret content
    code, staged = git(cwd, "diff", "--cached", "--name-only")
    if code != 0:
        deny("git_guard: cannot read staged files before commit; failing closed.")
    bad = [
        f
        for f in staged.splitlines()
        if f.startswith("corpus/")
        or f == "scripts/check_contract.py"
        or f.startswith(".claude/checksums/")
        or (os.path.basename(f).startswith(".env") and os.path.basename(f) != ".env.example")
    ]
    if bad:
        deny(
            "Refusing to commit protected/secret files: "
            + ", ".join(bad)
            + ". Unstage and restore them first."
        )
    _, diff = git(cwd, "diff", "--cached")
    if _OPENROUTER_KEY_RE.search(diff) or _KEY_ASSIGN_RE.search(diff):
        deny("Staged changes appear to contain an API key. Remove the secret first.")

    branch = current_branch(cwd)
    if branch is None:
        deny("git_guard: cannot read current branch for a commit; failing closed.")
    if branch not in ("main", "master"):
        return  # ordinary commit on a packet branch

    # On main: only the integration finalize commit is allowed.
    mcode, merge_head = git(cwd, "rev-parse", "-q", "--verify", "MERGE_HEAD")
    if mcode != 0 or not FULL_SHA.match(merge_head):
        deny(
            "Direct commits on main are not allowed. main only advances through "
            "the exact-SHA integration merge of a reviewed packet."
        )

    _, base = git(cwd, "rev-parse", "HEAD")
    if not FULL_SHA.match(base):
        deny("git_guard: cannot resolve main HEAD before merge; failing closed.")

    # The pending tree must differ from the reviewed commit only by review records.
    code, changed = git(cwd, "diff", "--cached", "--name-only", merge_head)
    if code != 0:
        deny("git_guard: cannot compare merge tree to the reviewed commit; failing closed.")
    non_review = [p for p in changed.splitlines() if p and not p.startswith("docs/reviews/")]
    if non_review:
        deny(
            "The merge commit must equal the reviewed tree plus only the review "
            "record. Unexpected staged changes: " + ", ".join(non_review) + "."
        )

    # A staged APPROVE review record must pin this exact base and head.
    records = [p for p in changed.splitlines() if p.startswith("docs/reviews/") and p.endswith(".md")]
    if not records:
        deny("Integration finalize requires a staged review record under docs/reviews/.")
    matched = False
    for path in records:
        rc, content = git(cwd, "show", ":" + path)
        if rc != 0:
            continue
        verdict = (frontmatter_field(content, "verdict") or "").upper()
        head_sha = frontmatter_field(content, "head_sha") or ""
        base_sha = frontmatter_field(content, "base_sha") or ""
        if verdict == "APPROVE" and head_sha == merge_head and base_sha == base:
            matched = True
            break
    if not matched:
        deny(
            "No staged review record APPROVES this exact merge. It must carry "
            f"verdict: APPROVE, head_sha: {merge_head[:12]}…, base_sha: {base[:12]}…."
        )


def main() -> None:
    data = load()
    tool_input = data.get("tool_input")
    if not isinstance(tool_input, dict):
        deny("git_guard: missing tool_input; failing closed.")
    command = tool_input.get("command")
    if command is None:
        allow()  # nothing to inspect
    if not isinstance(command, str):
        deny("git_guard: command is not a string; failing closed.")
    if not command.strip():
        allow()

    cwd = data.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    if not isinstance(cwd, str) or not cwd.strip():
        deny("git_guard: working directory undeterminable; failing closed.")

    check_destructive_git(command)

    has_add = bool(re.search(r"\bgit\s+(-C\s+\S+\s+)?add\b", command))
    has_commit = bool(re.search(r"\bgit\s+(-C\s+\S+\s+)?commit\b", command))
    if has_add and has_commit:
        deny("Stage and commit in separate commands so staged content can be verified first.")

    # rebase / cherry-pick / revert are rejected on main (history integrity).
    if re.search(r"\bgit\s+(-C\s+\S+\s+)?(rebase|cherry-pick|revert)\b", command):
        branch = current_branch(cwd)
        if branch is None:
            deny("git_guard: cannot read branch for a history-rewriting command; failing closed.")
        if branch in ("main", "master"):
            deny("rebase / cherry-pick / revert on main are prohibited; re-review on a packet branch.")

    for seg in re.split(r"&&|\|\||;|\n|\|", command):
        seg = seg.strip()
        if seg:
            check_segment(seg)

    check_staging(command)
    check_merge(command, cwd)
    check_commit(command, cwd)

    allow()


if __name__ == "__main__":
    main()
