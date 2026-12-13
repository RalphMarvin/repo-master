"""All direct interaction with Git lives here.

Uses GitPython when available and falls back to raw subprocess calls if
GitPython is not installed, so the rest of the app never has to care which
backend is in play.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

try:
    import git  # GitPython
    from git import InvalidGitRepositoryError, NoSuchPathError
    from git.exc import GitCommandError

    _HAS_GITPYTHON = True
except ImportError:  # pragma: no cover - fallback path
    _HAS_GITPYTHON = False


class GitServiceError(Exception):
    """Base class for all git-service failures."""


class RepositoryNotFoundError(GitServiceError):
    """The configured path does not exist."""


class NotAGitRepositoryError(GitServiceError):
    """The configured path exists but is not a Git repository."""


class DirtyWorkingTreeError(GitServiceError):
    """Local changes would be overwritten by the requested operation."""


class CheckoutFailedError(GitServiceError):
    """Branch checkout failed for a reason other than a dirty tree."""


class PullFailedError(GitServiceError):
    """git pull failed (conflict, network, detached HEAD, etc.)."""


class DetachedHeadError(GitServiceError):
    """Repository HEAD is detached; there is no "current branch"."""


@dataclass
class PullOutcome:
    success: bool
    message: str
    fast_forward: bool = False


def _run(args: list[str], cwd: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


class GitService:
    """Thin, safety-conscious wrapper around Git operations for one repo."""

    def __init__(self, path: str):
        self.path = path
        self._repo = None  # lazily populated when using GitPython

    # ---- validation -----------------------------------------------------

    def verify_exists(self) -> None:
        if not Path(self.path).exists():
            raise RepositoryNotFoundError(f"Path does not exist: {self.path}")

    def verify_is_git_repo(self) -> None:
        self.verify_exists()
        if _HAS_GITPYTHON:
            try:
                self._repo = git.Repo(self.path)
            except (InvalidGitRepositoryError, NoSuchPathError) as exc:
                raise NotAGitRepositoryError(
                    f"Not a git repository: {self.path}"
                ) from exc
        else:
            result = _run(["rev-parse", "--is-inside-work-tree"], self.path)
            if result.returncode != 0:
                raise NotAGitRepositoryError(f"Not a git repository: {self.path}")

    # ---- read state -------------------------------------------------------

    def current_branch(self) -> str:
        """Return the current branch name, raising if HEAD is detached."""
        if _HAS_GITPYTHON and self._repo is not None:
            if self._repo.head.is_detached:
                raise DetachedHeadError("Repository is in a detached HEAD state.")
            return self._repo.active_branch.name

        result = _run(["branch", "--show-current"], self.path)
        branch = result.stdout.strip()
        if result.returncode != 0:
            raise GitServiceError(result.stderr.strip() or "Failed to read branch.")
        if not branch:
            raise DetachedHeadError("Repository is in a detached HEAD state.")
        return branch

    def has_uncommitted_changes(self) -> bool:
        if _HAS_GITPYTHON and self._repo is not None:
            return self._repo.is_dirty(untracked_files=False)
        result = _run(["status", "--porcelain"], self.path)
        return bool(result.stdout.strip())

    # ---- mutating operations ----------------------------------------------

    def checkout(self, branch: str) -> None:
        """Check out ``branch``. Never forces; raises on any local changes."""
        if self.has_uncommitted_changes():
            raise DirtyWorkingTreeError(
                "Cannot switch branch. Local changes detected. "
                "Please commit or stash your changes."
            )

        if _HAS_GITPYTHON and self._repo is not None:
            try:
                self._repo.git.checkout(branch)
            except GitCommandError as exc:
                raise CheckoutFailedError(str(exc)) from exc
            return

        result = _run(["checkout", branch], self.path)
        if result.returncode != 0:
            raise CheckoutFailedError(result.stderr.strip())

    def pull(self, remote: str = "origin", branch: str | None = None) -> PullOutcome:
        """Run ``git pull`` (or ``git pull origin <branch>``).

        Never passes --force, never resets, never cleans.
        """
        args = ["pull"] if branch is None else ["pull", remote, branch]

        if _HAS_GITPYTHON and self._repo is not None:
            try:
                summary = self._repo.git.pull(*args[1:]) if branch else self._repo.git.pull()
                return PullOutcome(success=True, message=summary.strip() or "Already up to date.")
            except GitCommandError as exc:
                raise PullFailedError(str(exc)) from exc

        result = _run(args, self.path)
        if result.returncode != 0:
            raise PullFailedError(result.stderr.strip() or "git pull failed.")
        return PullOutcome(success=True, message=result.stdout.strip() or "Already up to date.")
