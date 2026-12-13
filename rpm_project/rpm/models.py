"""Data models used throughout Repo Master (RPM)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class PullCommandMode(str, Enum):
    """How ``git pull`` should be invoked."""

    ORIGIN = "origin"  # git pull origin <branch>
    DEFAULT = "default"  # git pull


class ProcessStatus(str, Enum):
    """Outcome of processing a single repository."""

    PULLED = "pulled"
    SKIPPED = "skipped"
    ERROR = "error"
    QUIT = "quit"


class PromptChoice(str, Enum):
    """Possible answers to the branch-switch prompt."""

    YES = "y"
    NO = "n"
    YES_TO_ALL = "a"
    SKIP = "s"
    QUIT = "q"


@dataclass
class Repository:
    """A single Git repository tracked by RPM."""

    name: str
    path: str
    default_branch: str = "development"
    group: str | None = None
    aliases: list[str] = field(default_factory=list)

    def matches(self, identifier: str) -> bool:
        """Return True if ``identifier`` refers to this repository."""
        identifier = identifier.strip().lower()
        if identifier == self.name.lower():
            return True
        return identifier in (alias.lower() for alias in self.aliases)


@dataclass
class GitSettings:
    """Global git-related configuration."""

    pull_command: PullCommandMode = PullCommandMode.ORIGIN
    confirm_before_pull: bool = True


@dataclass
class RpmConfig:
    """Top level configuration object persisted to disk."""

    repositories: list[Repository] = field(default_factory=list)
    git: GitSettings = field(default_factory=GitSettings)

    def find(self, identifier: str) -> Repository | None:
        for repo in self.repositories:
            if repo.matches(identifier):
                return repo
        return None

    def names(self) -> list[str]:
        return [repo.name for repo in self.repositories]


@dataclass
class RepositoryResult:
    """Outcome of processing one repository, used for the summary report."""

    repository: Repository
    status: ProcessStatus
    starting_branch: str | None = None
    switched_to: str | None = None
    message: str = ""
    duration_seconds: float = 0.0
