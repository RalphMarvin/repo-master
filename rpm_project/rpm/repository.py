"""Orchestrates the per-repository checkout + pull workflow.

This module contains no CLI or prompting code itself -- it's the business
logic layer that `cli.py` drives, and it's what unit tests target directly.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from enum import Enum
from typing import Callable

from rpm.git_service import (
    DetachedHeadError,
    DirtyWorkingTreeError,
    GitService,
    GitServiceError,
    NotAGitRepositoryError,
    PullFailedError,
    RepositoryNotFoundError,
)
from rpm.logger import get_logger
from rpm.models import (
    GitSettings,
    ProcessStatus,
    PromptChoice,
    PullCommandMode,
    Repository,
    RepositoryResult,
)


class SwitchDecision(str, Enum):
    """What the caller should do about a branch mismatch, decided by the
    prompt callback."""

    SWITCH = "switch"
    SKIP = "skip"
    QUIT = "quit"


# Callback signature: (repo, current_branch) -> PromptChoice
PromptCallback = Callable[[Repository, str], PromptChoice]


class QuitRequested(Exception):
    """Raised internally to unwind out of the batch loop on [Q]uit."""


def process_repository(
    repo: Repository,
    git_settings: GitSettings,
    ask_switch: PromptCallback,
    yes_to_all: bool,
    dry_run: bool = False,
) -> tuple[RepositoryResult, bool]:
    """Process a single repository: verify, checkout if needed, pull.

    Returns (result, updated_yes_to_all). ``ask_switch`` is only invoked
    when the branch differs from the repo's default branch and
    ``yes_to_all`` is not already active.

    Raises QuitRequested if the user chooses [Q]uit at the prompt.
    """
    logger = get_logger()
    start = time.perf_counter()
    service = GitService(repo.path)

    def _result(status: ProcessStatus, message: str, **kwargs) -> RepositoryResult:
        return RepositoryResult(
            repository=repo,
            status=status,
            message=message,
            duration_seconds=time.perf_counter() - start,
            **kwargs,
        )

    try:
        service.verify_exists()
    except RepositoryNotFoundError as exc:
        logger.warning("%s: %s", repo.name, exc)
        return _result(ProcessStatus.SKIPPED, "Repository not found. Skipping..."), yes_to_all

    try:
        service.verify_is_git_repo()
    except NotAGitRepositoryError as exc:
        logger.warning("%s: %s", repo.name, exc)
        return _result(ProcessStatus.SKIPPED, "Not a git repository. Skipping..."), yes_to_all

    try:
        current_branch = service.current_branch()
    except DetachedHeadError as exc:
        logger.error("%s: %s", repo.name, exc)
        return _result(ProcessStatus.ERROR, str(exc)), yes_to_all
    except GitServiceError as exc:
        logger.error("%s: %s", repo.name, exc)
        return _result(ProcessStatus.ERROR, str(exc)), yes_to_all

    switched_to: str | None = None

    if current_branch != repo.default_branch:
        if yes_to_all:
            choice = PromptChoice.YES
        else:
            choice = ask_switch(repo, current_branch)

        if choice == PromptChoice.QUIT:
            raise QuitRequested()
        if choice == PromptChoice.SKIP:
            return _result(
                ProcessStatus.SKIPPED,
                "Skipped by user.",
                starting_branch=current_branch,
            ), yes_to_all
        if choice == PromptChoice.NO:
            return _result(
                ProcessStatus.SKIPPED,
                "Branch switch declined; pull skipped.",
                starting_branch=current_branch,
            ), yes_to_all
        if choice == PromptChoice.YES_TO_ALL:
            yes_to_all = True

        # choice is YES or YES_TO_ALL -> attempt checkout
        if dry_run:
            switched_to = repo.default_branch
        else:
            try:
                service.checkout(repo.default_branch)
                switched_to = repo.default_branch
            except DirtyWorkingTreeError as exc:
                logger.warning("%s: %s", repo.name, exc)
                return _result(
                    ProcessStatus.ERROR, str(exc), starting_branch=current_branch
                ), yes_to_all
            except GitServiceError as exc:
                logger.error("%s: %s", repo.name, exc)
                return _result(
                    ProcessStatus.ERROR, str(exc), starting_branch=current_branch
                ), yes_to_all

    if dry_run:
        return _result(
            ProcessStatus.PULLED,
            "Dry run: would pull.",
            starting_branch=current_branch,
            switched_to=switched_to,
        ), yes_to_all

    try:
        target_branch = switched_to or current_branch
        if git_settings.pull_command == PullCommandMode.ORIGIN:
            outcome = service.pull(remote="origin", branch=target_branch)
        else:
            outcome = service.pull()
    except PullFailedError as exc:
        logger.error("%s: %s", repo.name, exc)
        return _result(
            ProcessStatus.ERROR, str(exc), starting_branch=current_branch, switched_to=switched_to
        ), yes_to_all

    logger.info("%s: %s", repo.name, outcome.message)
    return _result(
        ProcessStatus.PULLED,
        outcome.message,
        starting_branch=current_branch,
        switched_to=switched_to,
    ), yes_to_all
