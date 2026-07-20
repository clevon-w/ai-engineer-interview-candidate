#!/usr/bin/env python3
"""Deterministic subprocess tests for the bootstrap PreToolUse guards."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HARNESS_ROOT = Path(__file__).resolve().parents[2]
HOOKS = HARNESS_ROOT / ".claude" / "hooks"


def git(cwd: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True)
    return result.stdout.strip()


def init_repo(base: Path) -> tuple[Path, str]:
    repo = base / "repo"
    repo.mkdir()
    for directory in (
        "corpus", "scripts", ".claude/checksums", "evals/gold", "src", "tests", "docs/packets", "docs/reviews"
    ):
        (repo / directory).mkdir(parents=True, exist_ok=True)
    files = {
        "corpus/manifest.json": "{}\n",
        "corpus/guide.md": "pristine\n",
        "scripts/check_contract.py": "# protected\n",
        ".claude/checksums/protected.sha256": "manifest\n",
        "evals/gold/case.json": "{}\n",
        "evals/gold/.env.example": "NOT_A_REAL_SECRET=\n",
        "src/app.py": "VALUE = 1\n",
        "tests/test_app.py": "# test\n",
        "docs/requirements.md": "# requirements\n",
        "docs/decisions.md": "# decisions\n",
        "README.md": "# readme\n",
        ".env.example": "OPENROUTER_API_KEY=\n",
        "#": "literal shell-comment path\n",
        "~": "literal shell-home path\n",
    }
    for name, content in files.items():
        (repo / name).write_text(content, encoding="utf-8")
    git(repo, "init", "-b", "main")
    git(repo, "config", "user.name", "Harness Tests")
    git(repo, "config", "user.email", "harness@example.invalid")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "base")
    return repo, git(repo, "rev-parse", "HEAD")


def payload(tool: str, cwd: Path, **tool_input: object) -> dict:
    return {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input, "cwd": str(cwd)}


def invoke(script: str, data: object, root: Path, extra_env: dict[str, str] | None = None, raw: str | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["CLAUDE_PROJECT_DIR"] = str(root)
    if extra_env:
        env.update(extra_env)
    stdin = raw if raw is not None else json.dumps(data)
    return subprocess.run(["python3", str(HOOKS / script)], input=stdin, capture_output=True, text=True, env=env, check=False)


def decision(result: subprocess.CompletedProcess[str]) -> str | None:
    if not result.stdout:
        return None
    body = json.loads(result.stdout)
    if set(body) != {"hookSpecificOutput"}:
        raise AssertionError(f"unexpected denial envelope: {body}")
    output = body["hookSpecificOutput"]
    if set(output) != {"hookEventName", "permissionDecision", "permissionDecisionReason"}:
        raise AssertionError(f"unexpected denial fields: {output}")
    if output["hookEventName"] != "PreToolUse" or output["permissionDecision"] != "deny":
        raise AssertionError(f"invalid denial: {output}")
    if not isinstance(output["permissionDecisionReason"], str) or not output["permissionDecisionReason"]:
        raise AssertionError(f"invalid denial reason: {output}")
    expected_wire = json.dumps(body, separators=(",", ":")) + "\n"
    if result.stdout != expected_wire:
        raise AssertionError(f"non-canonical denial payload: {result.stdout!r}")
    return output["permissionDecisionReason"]


class RepoCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = Path(tempfile.mkdtemp(prefix="orbitmesh-guards-"))
        self.repo, self.base_sha = init_repo(self.temp)

    def tearDown(self) -> None:
        shutil.rmtree(self.temp, ignore_errors=True)

    def assert_allowed(self, result: subprocess.CompletedProcess[str]) -> None:
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "", result.stdout)

    def assert_denied(self, result: subprocess.CompletedProcess[str], contains: str | None = None) -> None:
        self.assertEqual(result.returncode, 0, result.stderr)
        reason = decision(result)
        self.assertIsNotNone(reason)
        if contains:
            self.assertIn(contains.lower(), reason.lower())

    def assert_denied_exact(self, result: subprocess.CompletedProcess[str], reason: str) -> None:
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(decision(result), reason)


class ProtectPathsTests(RepoCase):
    script = "protect_paths.py"

    def call(self, tool: str, path: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
        key = "notebook_path" if tool == "NotebookEdit" else "file_path"
        return invoke(self.script, payload(tool, cwd or self.repo, **{key: path}), self.repo)

    def test_protected_reads_are_allowed(self) -> None:
        self.assert_allowed(self.call("Read", "corpus/guide.md"))
        self.assert_allowed(self.call("Read", str(self.repo / "scripts/check_contract.py")))

    def test_all_protected_write_tools_are_denied(self) -> None:
        cases = [
            ("Edit", "corpus/guide.md"),
            ("Write", str(self.repo / "scripts/check_contract.py")),
            ("NotebookEdit", ".claude/checksums/protected.sha256"),
        ]
        for tool, path in cases:
            with self.subTest(tool=tool, path=path):
                self.assert_denied(self.call(tool, path), "protected")

    def test_env_variants_and_nested_env_are_denied(self) -> None:
        (self.repo / "nested").mkdir()
        (self.repo / ".env.vault").mkdir()
        (self.repo / ".env.vault" / "secret.txt").write_text("secret\n", encoding="utf-8")
        (self.repo / ".env.local").symlink_to(self.repo / "src" / "app.py")
        for name in (".env", ".env.local", ".env.production", "nested/.env.secret"):
            with self.subTest(name=name):
                self.assert_denied(self.call("Read", name), ".env")
        self.assert_allowed(self.call("Read", ".env.example"))
        self.assert_denied(self.call("Edit", ".env.example"), ".env")
        self.assert_denied(self.call("Read", ".env.vault/secret.txt"), ".env")

    def test_nested_cwd_traversal_and_symlink_are_canonicalized(self) -> None:
        nested = self.repo / "src" / "nested"
        nested.mkdir()
        self.assert_denied(self.call("Edit", "../../corpus/guide.md", nested), "protected")
        (self.repo / "src" / "corpus-link").symlink_to(self.repo / "corpus", target_is_directory=True)
        self.assert_denied(self.call("Write", "src/corpus-link/new.md"), "protected")

    def test_outside_or_alternate_cwd_fails_closed(self) -> None:
        outside = self.temp / "outside"
        outside.mkdir()
        self.assert_denied(self.call("Read", str(outside / "file.txt")), "inside")
        result = invoke(self.script, payload("Read", outside, file_path="file.txt"), self.repo)
        self.assert_denied(result, "cwd")
        invalid_root = self.repo / "src" / "app.py"
        result = invoke(self.script, payload("Read", invalid_root, file_path="child"), invalid_root)
        self.assert_denied(result, "invalid")

    def test_missing_nonexistent_leaf_under_existing_parent_is_safe(self) -> None:
        self.assert_allowed(self.call("Write", "src/new.py"))

    def test_malformed_and_incomplete_input_fail_closed(self) -> None:
        self.assert_denied_exact(invoke(self.script, {}, self.repo, raw="{"), "Malformed hook input.")
        self.assert_denied(invoke(self.script, {"hook_event_name": "PreToolUse"}, self.repo), "fields")
        data = payload("Read", self.repo, file_path="src/app.py")
        data["cwd"] = ""
        self.assert_denied(invoke(self.script, data, self.repo), "fields")


class CoordinatorGuardTests(RepoCase):
    script = "coordinator_guard.py"

    def call(self, tool: str, **tool_input: object) -> subprocess.CompletedProcess[str]:
        return invoke(self.script, payload(tool, self.repo, **tool_input), self.repo)

    def test_process_document_edits_allowed(self) -> None:
        for path in ("docs/requirements.md", "docs/decisions.md", "docs/packets/P-01.md", "docs/reviews/P-01.md"):
            with self.subTest(path=path):
                self.assert_allowed(self.call("Edit", file_path=path))

    def test_application_test_readme_and_gold_edits_denied(self) -> None:
        for path in ("src/app.py", "tests/test_app.py", "README.md", "evals/gold/case.json"):
            with self.subTest(path=path):
                self.assert_denied(self.call("Write", file_path=path), "limited")

    def test_git_inspection_and_exact_merge_shape_allowed(self) -> None:
        self.assert_allowed(self.call("Bash", command="git status"))
        self.assert_allowed(self.call("Bash", command=f"git merge --no-ff --no-commit {self.base_sha}"))
        self.assert_allowed(self.call("Bash", command="git merge --abort"))

    def test_arbitrary_compound_and_branch_name_merge_denied(self) -> None:
        for command in (
            "ls", "git status && whoami", "git merge --no-ff --no-commit packet/P-01", "python3 -c 'print(1)'",
            "git diff --no-index .env.local /dev/null", "git diff --output=corpus/guide.md",
            "git diff -- ':(top).env.local'", "git commit -m review --amend",
            "git diff $'--output=corpus/guide.md' --stat", "git diff {--output=corpus/guide.md,src/app.py}",
            "ruff format # --check --no-cache src", "git diff ~ --stat",
            "git commit -m *", "git commit -m '?'",
        ):
            with self.subTest(command=command):
                self.assert_denied(self.call("Bash", command=command), "catalog")

    def test_only_active_roster_agents_allowed(self) -> None:
        self.assert_allowed(self.call("Agent", subagent_type="reviewer"))
        self.assert_allowed(self.call("Agent", subagent_type="implementer"))
        for name in ("corpus-analyst", "release-verifier", "dynamic-agent", "worker"):
            with self.subTest(name=name):
                self.assert_denied(self.call("Agent", subagent_type=name), "only")
        self.assert_denied(self.call("Agent", subagent_type="reviewer", agent_type="dynamic-agent"), "ambiguous")
        self.assert_denied(self.call("Agent", subagent_type=123), "ambiguous")

    def test_second_writer_denied(self) -> None:
        worktree = self.temp / "writer"
        git(self.repo, "worktree", "add", "-b", "packet/P-99-writer", str(worktree), self.base_sha)
        self.assert_denied(self.call("Agent", subagent_type="implementer"), "already")

    def test_malformed_input_denied(self) -> None:
        self.assert_denied_exact(invoke(self.script, {}, self.repo, raw="not-json"), "Malformed hook input.")
        data = payload("Bash", self.repo, command="git status")
        data["cwd"] = ""
        self.assert_denied(invoke(self.script, data, self.repo), "fields")

    def test_bash_and_dispatch_require_repository_root_cwd(self) -> None:
        nested = self.repo / "docs"
        self.assert_denied(invoke(self.script, payload("Bash", nested, command="git status"), self.repo), "root")
        self.assert_denied(invoke(self.script, payload("Agent", nested, subagent_type="reviewer"), self.repo), "root")


class ImplementerGuardTests(RepoCase):
    script = "implementer_guard.py"

    def setUp(self) -> None:
        super().setUp()
        self.worktree = self.temp / "implementer"
        git(self.repo, "worktree", "add", "-b", "packet/P-90-test", str(self.worktree), self.base_sha)

    def call(self, tool: str, root: Path | None = None, cwd: Path | None = None, **tool_input: object) -> subprocess.CompletedProcess[str]:
        project = root or self.worktree
        return invoke(self.script, payload(tool, cwd or project, **tool_input), project)

    def test_ordinary_source_and_test_file_access_allowed(self) -> None:
        self.assert_allowed(self.call("Read", file_path="src/app.py"))
        self.assert_allowed(self.call("Edit", file_path="tests/test_app.py"))

    def test_gold_read_and_write_denied(self) -> None:
        self.assert_denied(self.call("Read", file_path="evals/gold/case.json"), "gold")
        self.assert_denied(self.call("Read", file_path="evals/gold/.env.example"), "gold")
        self.assert_denied(self.call("Write", file_path="evals/gold/new.json"), "gold")
        self.assert_denied(self.call("Bash", command="python3 -m unittest evals/gold"), "catalog")

    def test_harness_protected_and_secret_writes_denied(self) -> None:
        for path in (".claude/settings.json", "corpus/guide.md", "scripts/check_contract.py", ".env.example", ".env.local"):
            with self.subTest(path=path):
                self.assert_denied(self.call("Edit", file_path=path))

    def test_agent_is_always_denied(self) -> None:
        self.assert_denied(self.call("Agent", subagent_type="reviewer"), "nested")

    def test_packet_git_add_commit_and_verification_allowed(self) -> None:
        self.assert_allowed(self.call("Bash", command="git add src/app.py"))
        self.assert_allowed(self.call("Bash", command="git commit -m 'P-90: test'"))
        self.assert_allowed(self.call("Bash", command="python3 -m unittest tests/test_app.py"))
        self.assert_allowed(self.call("Bash", command="python3 .claude/tests/test_guards.py"))
        self.assert_allowed(self.call("Bash", command="python3 scripts/check_contract.py"))
        self.assert_allowed(self.call("Bash", command="ruff check --no-cache src"))
        self.assert_allowed(self.call("Bash", command="ruff format --check --no-cache src"))
        self.assert_allowed(self.call("Bash", command="mypy --no-incremental src"))

    def test_broad_staging_history_gold_and_globs_denied(self) -> None:
        for command in (
            "git add -u", "git add *", "git add ':(top)corpus/guide.md'", f"git show {self.base_sha}",
            "git diff -- ':(top)evals/gold/case.json'", "pytest evals/*", "pytest --junitxml=corpus/guide.md",
            "mypy --html-report=corpus src", "ruff check --fix-only src", "git commit -m probe -a",
            "ruff check --cache-dir corpus src", "ruff check --config evals/gold/case.json src",
            "ruff format --check --cache-dir corpus src",
            "pytest .", "ruff check --no-cache .", "mypy --no-incremental .",
            "git blame evals/./gold/case.json", "git diff -- evals/../evals/gold/case.json",
            "git ls-files evals/./gold/case.json",
        ):
            with self.subTest(command=command):
                self.assert_denied(self.call("Bash", command=command))

    def test_main_commit_and_mutating_or_external_commands_denied(self) -> None:
        self.assert_denied(self.call("Bash", root=self.repo, command="git commit -m bad"), "packet")
        commands = (
            "git merge main", "git rebase main", "git push origin HEAD", "git tag v1", "make eval",
            "pip install x", "uv sync", "curl https://example.com", "docker ps", "python3 -c 'print(1)'",
            "bash -c 'git status'", "git status && whoami", "pytest > result.txt",
            "git diff --output=corpus/guide.md", "git diff --no-index .env.local /dev/null",
            "git diff $'--output=corpus/guide.md' --stat", "git diff {--output=.env.local,src/app.py}",
            "ruff format # --check --no-cache src", "ruff check --no-cache ~",
        )
        for command in commands:
            with self.subTest(command=command):
                self.assert_denied(self.call("Bash", command=command))

    def test_file_tools_require_packet_branch_and_linked_worktree(self) -> None:
        self.assert_denied(self.call("Edit", root=self.repo, file_path="src/new.py"), "packet")

    def test_standalone_repo_under_worktrees_named_directory_is_denied(self) -> None:
        misleading_parent = self.temp / "worktrees"
        misleading_parent.mkdir()
        standalone, _ = init_repo(misleading_parent)
        git(standalone, "branch", "-m", "packet/P-99-misleading")
        self.assert_denied(self.call("Bash", root=standalone, command="git status"), "linked worktree")

    def test_external_verification_paths_and_nested_bash_cwd_denied(self) -> None:
        attacker = self.temp / "attacker_test.py"
        attacker.write_text("raise RuntimeError('must not execute')\n", encoding="utf-8")
        self.assert_denied(self.call("Bash", command=f"pytest {attacker}"), "catalog")
        self.assert_denied(self.call("Bash", command=f"python3 -m unittest discover -s {self.temp}"), "catalog")
        self.assert_denied(self.call("Bash", cwd=self.worktree / "docs", command="make test"), "root")

    def test_secret_alias_and_descendant_reads_denied(self) -> None:
        (self.worktree / ".env.vault").mkdir()
        (self.worktree / ".env.vault" / "secret.txt").write_text("secret\n", encoding="utf-8")
        (self.worktree / ".env.local").symlink_to(self.worktree / "src" / "app.py")
        self.assert_denied(self.call("Read", file_path=".env.local"), ".env")
        self.assert_denied(self.call("Read", file_path=".env.vault/secret.txt"), ".env")

    def test_malformed_input_denied(self) -> None:
        self.assert_denied_exact(invoke(self.script, {}, self.worktree, raw="["), "Malformed hook input.")
        data = payload("Bash", self.worktree, command="git status")
        data["cwd"] = ""
        self.assert_denied(invoke(self.script, data, self.worktree), "fields")


class ReviewerGuardTests(RepoCase):
    script = "reviewer_guard.py"

    def setUp(self) -> None:
        super().setUp()
        self.worktree = self.temp / "reviewer"
        git(self.repo, "worktree", "add", "--detach", str(self.worktree), self.base_sha)

    def call(self, tool: str, root: Path | None = None, cwd: Path | None = None, expected: str | None = None, **tool_input: object) -> subprocess.CompletedProcess[str]:
        project = root or self.worktree
        env = {} if expected is None else {"ORBITMESH_REVIEW_HEAD_SHA": expected}
        return invoke(self.script, payload(tool, cwd or project, **tool_input), project, env)

    def test_exact_detached_sha_and_approved_commands_allowed(self) -> None:
        self.assert_allowed(self.call("Bash", expected=self.base_sha, command="git status --short"))
        self.assert_allowed(self.call("Bash", expected=self.base_sha, command="python3 -m unittest tests/test_app.py"))
        self.assert_allowed(self.call("Bash", expected=self.base_sha, command="python3 .claude/tests/test_guards.py"))
        self.assert_allowed(self.call("Bash", expected=self.base_sha, command="ruff check --no-cache src"))
        self.assert_allowed(self.call("Bash", expected=self.base_sha, command="ruff format --check --no-cache src"))
        self.assert_allowed(self.call("Bash", expected=self.base_sha, command="mypy --no-incremental src"))

    def test_missing_wrong_sha_and_branch_checkout_denied(self) -> None:
        self.assert_denied(self.call("Bash", command="git status"), "ORBITMESH")
        self.assert_denied(self.call("Bash", expected="0" * 40, command="git status"), "exact")
        self.assert_denied(self.call("Bash", root=self.repo, expected=self.base_sha, command="git status"), "detached")

    def test_edits_and_agent_denied(self) -> None:
        self.assert_denied(self.call("Edit", expected=self.base_sha, file_path="src/app.py"), "read-only")
        self.assert_denied(self.call("Agent", expected=self.base_sha, subagent_type="implementer"), "cannot invoke")

    def test_git_mutation_install_network_docker_and_shell_syntax_denied(self) -> None:
        commands = (
            "git add src/app.py", "git commit -m bad", "git switch main", "git merge main", "git push origin HEAD",
            "pip install x", "curl https://example.com", "docker ps", "python3 -c 'print(1)'",
            "bash -c 'git status'", "git status | cat", "pytest > result.txt", "ruff check --fix src",
            "git diff --output=src/overwritten.py", "git diff --no-index .env.local /dev/null",
            "git diff $'--output=corpus/guide.md' --stat", "git diff {--output=.env.local,src/app.py}",
            "ruff format # --check --no-cache src", "ruff check --no-cache ~",
            "pytest --junitxml=corpus/guide.md", "pytest evals/*",
            "git diff -- ':(top).env.local'", "mypy --html-report=corpus src", "ruff check --fix-only src",
            "ruff check --cache-dir corpus src", "ruff check --config evals/gold/case.json src",
            "ruff format --check --cache-dir corpus src",
            "pytest .", "ruff check --no-cache .", "mypy --no-incremental .",
        )
        for command in commands:
            with self.subTest(command=command):
                self.assert_denied(self.call("Bash", expected=self.base_sha, command=command))

    def test_tracked_change_invalidates_review(self) -> None:
        (self.worktree / "src/app.py").write_text("VALUE = 2\n", encoding="utf-8")
        self.assert_denied(self.call("Bash", expected=self.base_sha, command="git status"), "tracked changes")

    def test_external_verification_paths_and_nested_bash_cwd_denied(self) -> None:
        attacker = self.temp / "attacker_test.py"
        attacker.write_text("raise RuntimeError('must not execute')\n", encoding="utf-8")
        self.assert_denied(self.call("Bash", expected=self.base_sha, command=f"pytest {attacker}"), "catalog")
        self.assert_denied(self.call("Bash", expected=self.base_sha, command=f"python3 -m unittest discover -s {self.temp}"), "catalog")
        self.assert_denied(self.call("Bash", cwd=self.worktree / "docs", expected=self.base_sha, command="make test"), "root")

    def test_malformed_input_denied(self) -> None:
        self.assert_denied_exact(invoke(self.script, {}, self.worktree, {"ORBITMESH_REVIEW_HEAD_SHA": self.base_sha}, raw="{"), "Malformed hook input.")
        data = payload("Bash", self.worktree, command="git status")
        data["cwd"] = ""
        self.assert_denied(invoke(self.script, data, self.worktree, {"ORBITMESH_REVIEW_HEAD_SHA": self.base_sha}), "fields")


if __name__ == "__main__":
    unittest.main()
