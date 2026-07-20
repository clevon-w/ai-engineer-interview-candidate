#!/usr/bin/env python3
"""Deterministic unit tests for every harness guard hook.

Runs offline with the standard library only::

    python3 .claude/tests/test_guards.py          # unittest runner, exit 0/1
    python3 -m pytest .claude/tests/test_guards.py # also discoverable

Each test drives the real hook script over a subprocess exactly as Claude Code
would: a JSON payload on stdin, ``CLAUDE_PROJECT_DIR`` in the environment. Hooks
always exit 0; an allow prints nothing, a denial prints the
``permissionDecision: deny`` structure. Git tests build throwaway repositories
so branch/merge/integration state is real, not mocked.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parent.parent / "hooks"


def run_hook(script: str, payload: dict, env_extra: dict | None = None) -> str:
    env = dict(os.environ)
    env.pop("CLAUDE_REVIEW_HEAD_SHA", None)
    if env_extra:
        env.update(env_extra)
    proc = subprocess.run(
        [sys.executable, str(HOOKS / script)],
        input=json.dumps(payload) if not isinstance(payload, str) else payload,
        capture_output=True,
        text=True,
        env=env,
    )
    assert proc.returncode == 0, f"{script} exited {proc.returncode}: {proc.stderr}"
    out = proc.stdout.strip()
    if not out:
        return "allow"
    data = json.loads(out)
    return data["hookSpecificOutput"]["permissionDecision"]


def raw_hook(script: str, raw_stdin: str, env_extra: dict | None = None) -> str:
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    proc = subprocess.run(
        [sys.executable, str(HOOKS / script)],
        input=raw_stdin,
        capture_output=True,
        text=True,
        env=env,
    )
    assert proc.returncode == 0
    out = proc.stdout.strip()
    if not out:
        return "allow"
    return json.loads(out)["hookSpecificOutput"]["permissionDecision"]


def git(cwd: Path, *args: str) -> str:
    r = subprocess.run(
        ["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True
    )
    return r.stdout.strip()


def make_project(root: Path) -> None:
    """A minimal project skeleton for path-guard tests."""
    (root / "corpus").mkdir(parents=True)
    (root / "corpus" / "manifest.json").write_text("{}")
    (root / "corpus" / "led-reference.md").write_text("# leds")
    (root / "scripts").mkdir()
    (root / "scripts" / "check_contract.py").write_text("# checker")
    (root / ".claude" / "checksums").mkdir(parents=True)
    (root / ".claude" / "checksums" / "protected.sha256").write_text("hash file")
    (root / "src").mkdir()
    (root / "src" / "app.py").write_text("x = 1")
    (root / "tests").mkdir()
    (root / "docs").mkdir()
    (root / "docs" / "requirements.md").write_text("# reqs")
    (root / "evals" / "gold").mkdir(parents=True)
    (root / "evals" / "gold" / "case.jsonl").write_text("{}")
    (root / ".env").write_text("SECRET=1")
    (root / ".env.local").write_text("SECRET=2")
    (root / ".env.production").write_text("SECRET=3")
    (root / ".env.example").write_text("SECRET=")


def edit(path: str, project: str, cwd: str | None = None) -> dict:
    return {
        "hook_event_name": "PreToolUse",
        "tool_name": "Edit",
        "tool_input": {"file_path": path},
        "cwd": cwd or project,
    }


def read(path: str, project: str) -> dict:
    return {
        "hook_event_name": "PreToolUse",
        "tool_name": "Read",
        "tool_input": {"file_path": path},
        "cwd": project,
    }


def bash(cmd: str, cwd: str) -> dict:
    return {
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": cmd},
        "cwd": cwd,
    }


# --------------------------------------------------------------------------
class ProtectPaths(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        make_project(self.root)
        self.p = str(self.root)
        self.env = {"CLAUDE_PROJECT_DIR": self.p}

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def h(self, payload: dict) -> str:
        return run_hook("protect_paths.py", payload, self.env)

    # allows
    def test_edit_ordinary_relative(self):
        self.assertEqual(self.h(edit("src/app.py", self.p)), "allow")

    def test_edit_ordinary_absolute(self):
        self.assertEqual(self.h(edit(str(self.root / "src" / "app.py"), self.p)), "allow")

    def test_read_corpus_allowed(self):
        self.assertEqual(self.h(read("corpus/led-reference.md", self.p)), "allow")

    def test_read_contract_allowed(self):
        self.assertEqual(self.h(read("scripts/check_contract.py", self.p)), "allow")

    def test_read_env_example_allowed(self):
        self.assertEqual(self.h(read(".env.example", self.p)), "allow")

    # secret denials (read + write, every variant)
    def test_read_env_denied(self):
        self.assertEqual(self.h(read(".env", self.p)), "deny")

    def test_read_env_local_denied(self):
        self.assertEqual(self.h(read(".env.local", self.p)), "deny")

    def test_read_env_production_denied(self):
        self.assertEqual(self.h(read(".env.production", self.p)), "deny")

    def test_write_env_denied(self):
        self.assertEqual(self.h(edit(".env", self.p)), "deny")

    # protected write denials
    def test_write_corpus_denied(self):
        self.assertEqual(self.h(edit("corpus/led-reference.md", self.p)), "deny")

    def test_write_new_corpus_file_denied(self):
        self.assertEqual(self.h(edit("corpus/new.md", self.p)), "deny")

    def test_write_contract_denied(self):
        self.assertEqual(self.h(edit("scripts/check_contract.py", self.p)), "deny")

    def test_write_checksums_denied(self):
        self.assertEqual(self.h(edit(".claude/checksums/protected.sha256", self.p)), "deny")

    # nested CWD + traversal + symlink
    def test_nested_cwd_traversal_corpus_denied(self):
        nested = str(self.root / "src")
        self.assertEqual(self.h(edit("../corpus/led-reference.md", self.p, cwd=nested)), "deny")

    def test_absolute_corpus_denied(self):
        self.assertEqual(self.h(edit(str(self.root / "corpus" / "x.md"), self.p)), "deny")

    def test_symlink_into_corpus_denied(self):
        link = self.root / "alias.md"
        os.symlink(self.root / "corpus" / "led-reference.md", link)
        self.assertEqual(self.h(edit("alias.md", self.p)), "deny")

    def test_symlinked_dir_into_corpus_denied(self):
        os.symlink(self.root / "corpus", self.root / "cdir")
        self.assertEqual(self.h(edit("cdir/led-reference.md", self.p)), "deny")

    # fail-closed
    def test_malformed_json_denied(self):
        self.assertEqual(raw_hook("protect_paths.py", "{not json", self.env), "deny")

    def test_empty_stdin_denied(self):
        self.assertEqual(raw_hook("protect_paths.py", "", self.env), "deny")

    def test_missing_path_denied(self):
        payload = {"tool_name": "Edit", "tool_input": {}, "cwd": self.p}
        self.assertEqual(run_hook("protect_paths.py", payload, self.env), "deny")


# --------------------------------------------------------------------------
class GitRepoMixin:
    def init_repo(self) -> Path:
        tmp = tempfile.mkdtemp()
        root = Path(tmp)
        git(root, "init", "-q", "-b", "main")
        git(root, "config", "user.email", "t@t")
        git(root, "config", "user.name", "t")
        (root / "a.txt").write_text("A")
        git(root, "add", "a.txt")
        git(root, "commit", "-q", "-m", "base")
        self.base = git(root, "rev-parse", "HEAD")
        git(root, "switch", "-q", "-c", "packet/P-99-x")
        (root / "b.txt").write_text("B")
        git(root, "add", "b.txt")
        git(root, "commit", "-q", "-m", "work")
        self.head = git(root, "rev-parse", "HEAD")
        git(root, "switch", "-q", "main")
        return root


class GitGuard(unittest.TestCase, GitRepoMixin):
    def setUp(self) -> None:
        self.root = self.init_repo()
        self.p = str(self.root)

    def tearDown(self) -> None:
        subprocess.run(["rm", "-rf", self.p])

    def h(self, cmd: str) -> str:
        return run_hook("git_guard.py", bash(cmd, self.p), {"CLAUDE_PROJECT_DIR": self.p})

    # allows
    def test_readonly_git_allowed(self):
        self.assertEqual(self.h("git status"), "allow")
        self.assertEqual(self.h("git log --oneline"), "allow")

    def test_packet_branch_commit_allowed(self):
        git(self.root, "switch", "-q", "packet/P-99-x")
        (self.root / "c.txt").write_text("C")
        git(self.root, "add", "c.txt")
        self.assertEqual(self.h("git commit -m more"), "allow")

    def test_merge_abort_allowed(self):
        self.assertEqual(self.h("git merge --abort"), "allow")

    # destructive denials
    def test_force_push_denied(self):
        self.assertEqual(self.h("git push --force origin main"), "deny")

    def test_force_with_lease_denied(self):
        self.assertEqual(self.h("git push --force-with-lease"), "deny")

    def test_clean_denied(self):
        self.assertEqual(self.h("git clean -fd"), "deny")

    def test_hard_reset_denied(self):
        self.assertEqual(self.h("git reset --hard HEAD~1"), "deny")

    def test_branch_force_delete_denied(self):
        self.assertEqual(self.h("git branch -D packet/P-99-x"), "deny")

    def test_worktree_force_remove_denied(self):
        self.assertEqual(self.h("git worktree remove --force ../wt"), "deny")

    def test_update_ref_denied(self):
        self.assertEqual(self.h("git update-ref refs/heads/main HEAD~1"), "deny")

    def test_rebase_on_main_denied(self):
        self.assertEqual(self.h("git rebase packet/P-99-x"), "deny")

    def test_cherry_pick_on_main_denied(self):
        self.assertEqual(self.h(f"git cherry-pick {self.head}"), "deny")

    # main protection
    def test_direct_commit_on_main_denied(self):
        (self.root / "d.txt").write_text("D")
        git(self.root, "add", "d.txt")
        self.assertEqual(self.h("git commit -m sneaky"), "deny")

    def test_protected_staging_denied(self):
        self.assertEqual(self.h("git add corpus/x.md"), "deny")

    def test_env_read_via_bash_denied(self):
        self.assertEqual(self.h("cat .env"), "deny")

    def test_print_secret_env_denied(self):
        self.assertEqual(self.h("printenv OPENROUTER_API_KEY"), "deny")

    def test_protected_mutation_denied(self):
        self.assertEqual(self.h("rm corpus/led-reference.md"), "deny")

    def test_add_and_commit_same_command_denied(self):
        self.assertEqual(self.h("git add . && git commit -m x"), "deny")

    # merge form
    def test_branch_name_merge_denied(self):
        self.assertEqual(self.h("git merge --no-ff --no-commit packet/P-99-x"), "deny")

    def test_missing_flags_merge_denied(self):
        self.assertEqual(self.h(f"git merge {self.head}"), "deny")

    def test_exact_merge_command_allowed(self):
        self.assertEqual(self.h(f"git merge --no-ff --no-commit {self.head}"), "allow")

    # integration finalize
    def _start_merge_and_record(self, base_sha: str, head_sha: str, verdict: str = "APPROVE"):
        subprocess.run(
            ["git", "-C", self.p, "merge", "--no-ff", "--no-commit", self.head],
            capture_output=True,
        )
        rev = self.root / "docs" / "reviews"
        rev.mkdir(parents=True, exist_ok=True)
        (rev / "P-99.md").write_text(
            f"---\npacket_id: P-99\nbase_sha: {base_sha}\nhead_sha: {head_sha}\n"
            f"reviewer: reviewer\nverdict: {verdict}\n---\nok\n"
        )
        git(self.root, "add", "docs/reviews/P-99.md")

    def test_valid_integration_commit_allowed(self):
        self._start_merge_and_record(self.base, self.head)
        self.assertEqual(self.h("git commit -m 'merge P-99'"), "allow")

    def test_integration_second_parent_is_reviewed_head(self):
        self._start_merge_and_record(self.base, self.head)
        git(self.root, "commit", "-m", "merge P-99")
        self.assertEqual(git(self.root, "rev-parse", "HEAD^2"), self.head)

    def test_stale_base_denied(self):
        self._start_merge_and_record("0" * 40, self.head)
        self.assertEqual(self.h("git commit -m merge"), "deny")

    def test_stale_head_denied(self):
        self._start_merge_and_record(self.base, "0" * 40)
        self.assertEqual(self.h("git commit -m merge"), "deny")

    def test_non_approve_record_denied(self):
        self._start_merge_and_record(self.base, self.head, verdict="REQUEST_CHANGES")
        self.assertEqual(self.h("git commit -m merge"), "deny")

    def test_missing_record_denied(self):
        subprocess.run(
            ["git", "-C", self.p, "merge", "--no-ff", "--no-commit", self.head],
            capture_output=True,
        )
        self.assertEqual(self.h("git commit -m merge"), "deny")

    def test_tampered_merge_denied(self):
        self._start_merge_and_record(self.base, self.head)
        (self.root / "extra.txt").write_text("sneaky")
        git(self.root, "add", "extra.txt")
        self.assertEqual(self.h("git commit -m merge"), "deny")

    def test_staged_key_scan_denied(self):
        fake = "sk-" + "or-" + "v1-" + "A" * 24
        git(self.root, "switch", "-q", "packet/P-99-x")
        (self.root / "leak.txt").write_text(fake)
        git(self.root, "add", "leak.txt")
        self.assertEqual(self.h("git commit -m leak"), "deny")

    def test_malformed_denied(self):
        self.assertEqual(raw_hook("git_guard.py", "{bad", {"CLAUDE_PROJECT_DIR": self.p}), "deny")


# --------------------------------------------------------------------------
class CoordinatorGuard(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        make_project(self.root)
        self.p = str(self.root)
        self.env = {"CLAUDE_PROJECT_DIR": self.p}

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def w(self, path: str) -> str:
        return run_hook("coordinator_guard.py", edit(path, self.p), self.env)

    def b(self, cmd: str) -> str:
        return run_hook("coordinator_guard.py", bash(cmd, self.p), self.env)

    def agent(self, kind: str) -> str:
        payload = {
            "tool_name": "Agent",
            "tool_input": {"subagent_type": kind, "description": "x", "prompt": "y"},
            "cwd": self.p,
        }
        return run_hook("coordinator_guard.py", payload, self.env)

    def test_docs_edit_allowed(self):
        self.assertEqual(self.w("docs/requirements.md"), "allow")

    def test_packets_edit_allowed(self):
        self.assertEqual(self.w("docs/packets/P-01.md"), "allow")

    def test_gold_edit_allowed(self):
        self.assertEqual(self.w("evals/gold/case.jsonl"), "allow")

    def test_app_edit_denied(self):
        self.assertEqual(self.w("src/app.py"), "deny")

    def test_test_edit_denied(self):
        self.assertEqual(self.w("tests/test_x.py"), "deny")

    def test_readme_edit_denied(self):
        self.assertEqual(self.w("README.md"), "deny")

    def test_harness_edit_denied(self):
        self.assertEqual(self.w(".claude/settings.json"), "deny")

    def test_readonly_git_allowed(self):
        self.assertEqual(self.b("git status"), "allow")

    def test_guard_tests_allowed(self):
        self.assertEqual(self.b("python3 .claude/tests/test_guards.py"), "allow")

    def test_checksum_verify_allowed(self):
        self.assertEqual(self.b("shasum -a 256 -c .claude/checksums/protected.sha256"), "allow")

    def test_arbitrary_bash_denied(self):
        self.assertEqual(self.b("rm -rf /tmp/x"), "deny")

    def test_curl_denied(self):
        self.assertEqual(self.b("curl http://example.com"), "deny")

    def test_shell_operator_denied(self):
        self.assertEqual(self.b("git status && rm x"), "deny")

    def test_dispatch_implementer_allowed(self):
        self.assertEqual(self.agent("implementer"), "allow")

    def test_dispatch_reviewer_allowed(self):
        self.assertEqual(self.agent("reviewer"), "allow")

    def test_dispatch_deferred_agent_denied(self):
        self.assertEqual(self.agent("corpus-analyst"), "deny")

    def test_dispatch_unknown_agent_denied(self):
        self.assertEqual(self.agent("general-purpose"), "deny")

    def test_malformed_denied(self):
        self.assertEqual(raw_hook("coordinator_guard.py", "nope", self.env), "deny")

    # agent_id routing: subagents carry an agent_id and run their own guard, so
    # coordinator_guard exempts them; the main session (no agent_id) is governed.
    def test_subagent_call_exempt(self):
        payload = {"tool_name": "Edit", "tool_input": {"file_path": "src/app.py"},
                   "cwd": self.p, "agent_id": "sub-abc123"}
        self.assertEqual(run_hook("coordinator_guard.py", payload, self.env), "allow")

    def test_subagent_bash_exempt(self):
        payload = {"tool_name": "Bash", "tool_input": {"command": "rm -rf /tmp/x"},
                   "cwd": self.p, "agent_id": "sub-abc123"}
        self.assertEqual(run_hook("coordinator_guard.py", payload, self.env), "allow")

    def test_main_session_enforced_without_agent_id(self):
        payload = {"tool_name": "Edit", "tool_input": {"file_path": "src/app.py"}, "cwd": self.p}
        self.assertEqual(run_hook("coordinator_guard.py", payload, self.env), "deny")

    # NOTE: "one writer at a time" is procedural, not hook-enforced — a stateless
    # PreToolUse hook cannot see concurrent subagents without Stop/SubagentStop
    # hooks, which the spec forbids. The base_sha==HEAD merge gate in git_guard
    # prevents two divergent branches from both integrating. See report.


# --------------------------------------------------------------------------
class ImplementerGuard(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        make_project(self.root)
        self.p = str(self.root)
        self.env = {"CLAUDE_PROJECT_DIR": self.p}

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def w(self, path: str) -> str:
        return run_hook("implementer_guard.py", edit(path, self.p), self.env)

    def r(self, path: str) -> str:
        return run_hook("implementer_guard.py", read(path, self.p), self.env)

    def b(self, cmd: str) -> str:
        return run_hook("implementer_guard.py", bash(cmd, self.p), self.env)

    def test_source_edit_allowed(self):
        self.assertEqual(self.w("src/app.py"), "allow")

    def test_dev_test_edit_allowed(self):
        self.assertEqual(self.w("tests/test_app.py"), "allow")

    def test_gold_write_denied(self):
        self.assertEqual(self.w("evals/gold/case.jsonl"), "deny")

    def test_gold_read_denied(self):
        self.assertEqual(self.r("evals/gold/case.jsonl"), "deny")

    def test_gold_read_via_bash_denied(self):
        self.assertEqual(self.b("cat evals/gold/case.jsonl"), "deny")

    def test_harness_write_denied(self):
        self.assertEqual(self.w(".claude/settings.json"), "deny")

    def test_protected_write_denied(self):
        self.assertEqual(self.w("corpus/led-reference.md"), "deny")

    def test_env_read_denied(self):
        self.assertEqual(self.r(".env"), "deny")

    def test_agent_denied(self):
        payload = {"tool_name": "Agent", "tool_input": {"subagent_type": "reviewer"}, "cwd": self.p}
        self.assertEqual(run_hook("implementer_guard.py", payload, self.env), "deny")

    def test_pytest_allowed(self):
        self.assertEqual(self.b("pytest tests/ -q"), "allow")

    def test_git_commit_allowed(self):
        self.assertEqual(self.b("git commit -m work"), "allow")

    def test_merge_denied(self):
        self.assertEqual(self.b("git merge main"), "deny")

    def test_push_denied(self):
        self.assertEqual(self.b("git push origin HEAD"), "deny")

    def test_make_eval_denied(self):
        self.assertEqual(self.b("make eval"), "deny")

    def test_pip_install_denied(self):
        self.assertEqual(self.b("pip install requests"), "deny")

    def test_uv_add_denied(self):
        self.assertEqual(self.b("uv add requests"), "deny")

    def test_network_denied(self):
        self.assertEqual(self.b("curl http://x"), "deny")

    def test_docker_denied(self):
        self.assertEqual(self.b("docker compose up"), "deny")

    def test_shell_wrapper_denied(self):
        self.assertEqual(self.b("bash -c 'rm x'"), "deny")

    def test_pipe_denied(self):
        self.assertEqual(self.b("pytest | tail"), "deny")

    def test_malformed_denied(self):
        self.assertEqual(raw_hook("implementer_guard.py", "{", self.env), "deny")


# --------------------------------------------------------------------------
class ReviewerGuard(unittest.TestCase, GitRepoMixin):
    def setUp(self) -> None:
        self.root = self.init_repo()
        self.p = str(self.root)
        # detach at the reviewed head
        git(self.root, "switch", "-q", "--detach", self.head)

    def tearDown(self) -> None:
        subprocess.run(["rm", "-rf", self.p])

    def b(self, cmd: str, env_extra: dict | None = None) -> str:
        env = {"CLAUDE_PROJECT_DIR": self.p}
        if env_extra:
            env.update(env_extra)
        return run_hook("reviewer_guard.py", bash(cmd, self.p), env)

    def test_edit_denied(self):
        self.assertEqual(run_hook("reviewer_guard.py", edit("src/app.py", self.p), {"CLAUDE_PROJECT_DIR": self.p}), "deny")

    def test_agent_denied(self):
        payload = {"tool_name": "Agent", "tool_input": {"subagent_type": "implementer"}, "cwd": self.p}
        self.assertEqual(run_hook("reviewer_guard.py", payload, {"CLAUDE_PROJECT_DIR": self.p}), "deny")

    def test_readonly_git_allowed(self):
        self.assertEqual(self.b("git diff HEAD~1"), "allow")

    def test_detach_command_allowed(self):
        self.assertEqual(self.b(f"git switch --detach {self.head}"), "allow")

    def test_pytest_when_detached_allowed(self):
        self.assertEqual(self.b("pytest -q"), "allow")

    def test_pytest_at_exact_sha_allowed(self):
        self.assertEqual(self.b("pytest -q", {"CLAUDE_REVIEW_HEAD_SHA": self.head}), "allow")

    def test_pytest_at_wrong_sha_denied(self):
        self.assertEqual(self.b("pytest -q", {"CLAUDE_REVIEW_HEAD_SHA": "0" * 40}), "deny")

    def test_verification_on_branch_denied(self):
        git(self.root, "switch", "-q", "main")
        self.assertEqual(self.b("pytest -q"), "deny")

    def test_branch_checkout_denied(self):
        self.assertEqual(self.b("git checkout main"), "deny")

    def test_git_mutation_denied(self):
        self.assertEqual(self.b("git commit -m x"), "deny")

    def test_install_denied(self):
        self.assertEqual(self.b("pip install x"), "deny")

    def test_network_denied(self):
        self.assertEqual(self.b("wget http://x"), "deny")

    def test_docker_denied(self):
        self.assertEqual(self.b("docker run x"), "deny")

    def test_redirection_denied(self):
        self.assertEqual(self.b("pytest > out.txt"), "deny")

    def test_interpreter_wrapper_denied(self):
        self.assertEqual(self.b("python -c 'import os'"), "deny")

    def test_malformed_denied(self):
        self.assertEqual(raw_hook("reviewer_guard.py", "", {"CLAUDE_PROJECT_DIR": self.p}), "deny")


if __name__ == "__main__":
    unittest.main(verbosity=2)
