"""Interactive prompts shown to the user during `rpm pull`."""

from __future__ import annotations

from rich.console import Console
from rich.prompt import Confirm

from rpm.models import PromptChoice, Repository

console = Console()


def prompt_branch_switch(repo: Repository, current_branch: str) -> PromptChoice:
    """Ask the user whether to switch ``repo`` from its current branch.

    Returns one of PromptChoice.{YES, NO, YES_TO_ALL, SKIP, QUIT}.
    """
    console.print(f"\n[bold]Repository:[/bold] {repo.name}")
    console.print(f"[bold]Current branch:[/bold] [yellow]{current_branch}[/yellow]")
    console.print(f"Switch to [green]{repo.default_branch}[/green]?\n")
    console.print("  [Y] Yes")
    console.print("  [N] No")
    console.print("  [A] Yes to All")
    console.print("  [S] Skip this repository")
    console.print("  [Q] Quit")

    valid = {c.value for c in PromptChoice}
    while True:
        raw = console.input("\n> ").strip().lower()
        if raw in valid:
            return PromptChoice(raw)
        console.print("[red]Please enter one of Y, N, A, S, Q.[/red]")


def confirm_run(repo_count: int) -> bool:
    """Ask for a final go-ahead before starting the pull workflow."""
    return Confirm.ask(
        f"Ready to pull latest changes for [bold]{repo_count}[/bold] "
        f"repositor{'y' if repo_count == 1 else 'ies'}. Continue?",
        default=True,
    )
