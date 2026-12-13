import subprocess
from pathlib import Path

import pytest

from rpm.models import GitSettings, ProcessStatus, PromptChoice, PullCommandMode, Repository
from rpm.repository import QuitRequested, process_repository


def _init_repo(path: Path, branch: str = "development") -> None:
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-b", branch], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=path, check=True)
    (path / "README.md").write_text("hello\n")
    subprocess.run(["git", "add", "."], cwd=path, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=path, check=True, capture_output=True)


def _clone(src: Path, dest: Path) -> None:
    subprocess.run(["git", "clone", str(src), str(dest)], check=True, capture_output=True)


@pytest.fixture
def git_settings():
    return GitSettings(pull_command=PullCommandMode.DEFAULT, confirm_before_pull=False)


def test_missing_repo_is_skipped(tmp_path: Path, git_settings):
    repo = Repository(name="ghost", path=str(tmp_path / "nope"))
    result, yta = process_repository(repo, git_settings, lambda r, b: PromptChoice.YES, False)
    assert result.status == ProcessStatus.SKIPPED
    assert "not found" in result.message.lower()


def test_repo_on_default_branch_pulls_without_prompt(tmp_path: Path, git_settings):
    origin = tmp_path / "origin"
    _init_repo(origin, branch="development")
    clone = tmp_path / "clone"
    _clone(origin, clone)

    repo = Repository(name="api", path=str(clone), default_branch="development")

    def fail_if_called(r, b):
        raise AssertionError("Should not prompt when already on default branch")

    result, yta = process_repository(repo, git_settings, fail_if_called, False)
    assert result.status == ProcessStatus.PULLED


def test_branch_mismatch_prompts_and_switches(tmp_path: Path, git_settings):
    origin = tmp_path / "origin"
    _init_repo(origin, branch="main")
    subprocess.run(["git", "branch", "development"], cwd=origin, check=True, capture_output=True)
    clone = tmp_path / "clone"
    _clone(origin, clone)
    subprocess.run(["git", "checkout", "main"], cwd=clone, check=True, capture_output=True)

    repo = Repository(name="api", path=str(clone), default_branch="development")

    calls = []

    def ask(r, branch):
        calls.append(branch)
        return PromptChoice.YES

    result, yta = process_repository(repo, git_settings, ask, False)
    assert calls == ["main"]
    assert result.status == ProcessStatus.PULLED
    assert result.switched_to == "development"


def test_branch_mismatch_skip_choice(tmp_path: Path, git_settings):
    origin = tmp_path / "origin"
    _init_repo(origin, branch="main")
    subprocess.run(["git", "branch", "development"], cwd=origin, check=True, capture_output=True)
    clone = tmp_path / "clone"
    _clone(origin, clone)
    subprocess.run(["git", "checkout", "main"], cwd=clone, check=True, capture_output=True)

    repo = Repository(name="api", path=str(clone), default_branch="development")
    result, yta = process_repository(repo, git_settings, lambda r, b: PromptChoice.SKIP, False)
    assert result.status == ProcessStatus.SKIPPED


def test_branch_mismatch_quit_raises(tmp_path: Path, git_settings):
    origin = tmp_path / "origin"
    _init_repo(origin, branch="main")
    subprocess.run(["git", "branch", "development"], cwd=origin, check=True, capture_output=True)
    clone = tmp_path / "clone"
    _clone(origin, clone)
    subprocess.run(["git", "checkout", "main"], cwd=clone, check=True, capture_output=True)

    repo = Repository(name="api", path=str(clone), default_branch="development")
    with pytest.raises(QuitRequested):
        process_repository(repo, git_settings, lambda r, b: PromptChoice.QUIT, False)


def test_yes_to_all_skips_further_prompts(tmp_path: Path, git_settings):
    origin = tmp_path / "origin"
    _init_repo(origin, branch="main")
    subprocess.run(["git", "branch", "development"], cwd=origin, check=True, capture_output=True)
    clone = tmp_path / "clone"
    _clone(origin, clone)
    subprocess.run(["git", "checkout", "main"], cwd=clone, check=True, capture_output=True)

    repo = Repository(name="api", path=str(clone), default_branch="development")

    def fail_if_called(r, b):
        raise AssertionError("Should not prompt when yes_to_all is already active")

    result, yta = process_repository(repo, git_settings, fail_if_called, True)
    assert result.status == ProcessStatus.PULLED
    assert yta is True


def test_dry_run_does_not_change_branch(tmp_path: Path, git_settings):
    origin = tmp_path / "origin"
    _init_repo(origin, branch="main")
    subprocess.run(["git", "branch", "development"], cwd=origin, check=True, capture_output=True)
    clone = tmp_path / "clone"
    _clone(origin, clone)
    subprocess.run(["git", "checkout", "main"], cwd=clone, check=True, capture_output=True)

    repo = Repository(name="api", path=str(clone), default_branch="development")
    result, yta = process_repository(
        repo, git_settings, lambda r, b: PromptChoice.YES, False, dry_run=True
    )
    assert result.status == ProcessStatus.PULLED
    assert "dry run" in result.message.lower()

    # Branch should be unchanged on disk.
    current = subprocess.run(
        ["git", "branch", "--show-current"], cwd=clone, capture_output=True, text=True
    ).stdout.strip()
    assert current == "main"
