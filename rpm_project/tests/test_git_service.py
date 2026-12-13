import subprocess
from pathlib import Path

import pytest

from rpm.git_service import (
    DetachedHeadError,
    DirtyWorkingTreeError,
    GitService,
    NotAGitRepositoryError,
    RepositoryNotFoundError,
)


def _init_repo(path: Path, branch: str = "development") -> None:
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-b", branch], cwd=path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=path, check=True)
    (path / "README.md").write_text("hello\n")
    subprocess.run(["git", "add", "."], cwd=path, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=path, check=True, capture_output=True)


def test_verify_exists_raises_when_missing(tmp_path: Path):
    service = GitService(str(tmp_path / "nope"))
    with pytest.raises(RepositoryNotFoundError):
        service.verify_exists()


def test_verify_is_git_repo_raises_for_plain_dir(tmp_path: Path):
    plain = tmp_path / "plain"
    plain.mkdir()
    service = GitService(str(plain))
    with pytest.raises(NotAGitRepositoryError):
        service.verify_is_git_repo()


def test_current_branch_detects_branch(tmp_path: Path):
    repo_path = tmp_path / "repo"
    _init_repo(repo_path, branch="development")
    service = GitService(str(repo_path))
    service.verify_is_git_repo()
    assert service.current_branch() == "development"


def test_checkout_switches_branch(tmp_path: Path):
    repo_path = tmp_path / "repo"
    _init_repo(repo_path, branch="main")
    subprocess.run(["git", "checkout", "-b", "development"], cwd=repo_path, check=True, capture_output=True)
    subprocess.run(["git", "checkout", "main"], cwd=repo_path, check=True, capture_output=True)

    service = GitService(str(repo_path))
    service.verify_is_git_repo()
    assert service.current_branch() == "main"
    service.checkout("development")
    assert service.current_branch() == "development"


def test_checkout_with_dirty_tree_raises(tmp_path: Path):
    repo_path = tmp_path / "repo"
    _init_repo(repo_path, branch="main")
    subprocess.run(["git", "checkout", "-b", "development"], cwd=repo_path, check=True, capture_output=True)
    subprocess.run(["git", "checkout", "main"], cwd=repo_path, check=True, capture_output=True)
    (repo_path / "README.md").write_text("dirty change\n")

    service = GitService(str(repo_path))
    service.verify_is_git_repo()
    with pytest.raises(DirtyWorkingTreeError):
        service.checkout("development")


def test_has_uncommitted_changes(tmp_path: Path):
    repo_path = tmp_path / "repo"
    _init_repo(repo_path)
    service = GitService(str(repo_path))
    service.verify_is_git_repo()
    assert service.has_uncommitted_changes() is False
    (repo_path / "README.md").write_text("changed\n")
    assert service.has_uncommitted_changes() is True
