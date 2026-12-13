"""Repo Master (RPM) command-line interface."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table
from rich.text import Text
from typer.core import TyperGroup

from rpm import __version__
from rpm.config import (
    ConfigError,
    add_repository,
    config_exists,
    default_config,
    load_config,
    remove_repository,
    save_config,
)
from rpm.git_service import GitServiceError, RepositoryNotFoundError
from rpm.logger import setup_logger
from rpm.models import ProcessStatus
from rpm.prompts import confirm_run, prompt_branch_switch
from rpm.repository import QuitRequested, process_repository
from rpm.utils import get_config_path, parse_comma_separated, timer

console = Console()


class _RpmTyperGroup(TyperGroup):
    def format_help(self, ctx, formatter) -> None:
        banner = Text(
            " ____   ____   __  __\n"
            "|  _ \\ |  _ \\ |  \\/  |\n"
            "| |_) || |_) || |\\/| |\n"
            "|  _ < |  __/ | |  | |\n"
            "|_| \\_\\|_|    |_|  |_|\n",
            style="bold cyan",
        )
        banner.append(f"\nRepo Master v{__version__}", style="bold")
        console.print(banner)
        super().format_help(ctx, formatter)


app = typer.Typer(
    name="rpm",
    cls=_RpmTyperGroup,
    help="Repo Master - automate repetitive Git workflows across multiple repositories.",
    add_completion=True,
    no_args_is_help=True,
)


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"rpm {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Optional[bool] = typer.Option(
        None, "--version", callback=_version_callback, is_eager=True, help="Show version and exit."
    ),
) -> None:
    """Repo Master (RPM)."""


# --------------------------------------------------------------------------
# rpm init
# --------------------------------------------------------------------------


@app.command()
def init() -> None:
    """Create a fresh RPM configuration file."""
    path = get_config_path()
    if config_exists(path):
        overwrite = typer.confirm(
            f"Configuration already exists at {path}. Overwrite?", default=False
        )
        if not overwrite:
            console.print("[yellow]Aborted.[/yellow]")
            raise typer.Exit(code=0)

    save_config(default_config(), path)
    console.print(f"[green]✓[/green] Created configuration at [bold]{path}[/bold]")


# --------------------------------------------------------------------------
# rpm add / remove / list
# --------------------------------------------------------------------------


@app.command()
def add(
    name: Optional[str] = typer.Argument(None, help="Friendly name for the repository."),
    path: Optional[str] = typer.Argument(None, help="Path to the repository."),
    default_branch: str = typer.Option(
        "development", "--branch", "-b", help="Branch RPM should keep this repo on."
    ),
    group: Optional[str] = typer.Option(None, "--group", "-g", help="Optional group name."),
) -> None:
    """Add the current Git repository, or a named repository by path."""
    if name is None and path is None:
        repo_path = Path.cwd().resolve()
        name = repo_path.name
    elif name is None or path is None:
        console.print("[red]Error:[/red] Provide both a repository name and path, or neither.")
        raise typer.Exit(code=2)
    else:
        repo_path = Path(path).expanduser().resolve()

    if not _is_git_repository_root(repo_path):
        console.print(
            f"[red]Error:[/red] {repo_path} is not a Git repository root. "
            "Run 'git init' there first."
        )
        raise typer.Exit(code=1)

    config = _load_or_exit()
    try:
        add_repository(config, name, str(repo_path), default_branch=default_branch, group=group)
    except ConfigError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1)
    save_config(config)
    console.print(f"[green]✓[/green] Added [bold]{name}[/bold] -> {repo_path}")


@app.command()
def remove(
    name: Optional[str] = typer.Argument(None, help="Name of the repository to remove.")
) -> None:
    """Remove a repository from the configuration."""
    config = _load_or_exit()
    if name is None:
        current_path = Path.cwd().resolve()
        repo = next(
            (
                configured_repo
                for configured_repo in config.repositories
                if Path(configured_repo.path).expanduser().resolve() == current_path
            ),
            None,
        )
        if repo is None:
            console.print(
                f"[red]Error:[/red] No configured repository matches {current_path}."
            )
            raise typer.Exit(code=1)
    else:
        repo = config.find(name)
        if repo is None:
            console.print(f"[red]Error:[/red] No repository named '{name}' found.")
            raise typer.Exit(code=1)

    if not typer.confirm(f"Remove repository '{repo.name}'?", default=False):
        console.print("[yellow]Aborted.[/yellow]")
        raise typer.Exit(code=0)

    try:
        remove_repository(config, repo.name)
    except ConfigError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1)
    save_config(config)
    console.print(f"[green]✓[/green] Removed [bold]{repo.name}[/bold]")


@app.command(name="list")
def list_repos() -> None:
    """List all configured repositories."""
    config = _load_or_exit()
    if not config.repositories:
        console.print("[yellow]No repositories configured yet. Use 'rpm add'.[/yellow]")
        raise typer.Exit(code=0)

    console.print("[bold]Configured repositories[/bold]\n")
    for repo in config.repositories:
        console.print(f"[green]✓[/green] {repo.name}")
        console.print(f"  {repo.path}")
        console.print(f"  [dim]default branch: {repo.default_branch}[/dim]")
        if repo.group:
            console.print(f"  [dim]group: {repo.group}[/dim]")
        console.print()


# --------------------------------------------------------------------------
# rpm config
# --------------------------------------------------------------------------


@app.command()
def config() -> None:
    """View the current configuration."""
    cfg = _load_or_exit()
    console.print(f"[bold]Config file:[/bold] {get_config_path()}\n")
    table = Table(show_header=True, header_style="bold")
    table.add_column("Setting")
    table.add_column("Value")
    table.add_row("git.pull_command", cfg.git.pull_command.value)
    table.add_row("git.confirm_before_pull", str(cfg.git.confirm_before_pull))
    table.add_row("repositories", str(len(cfg.repositories)))
    console.print(table)


# --------------------------------------------------------------------------
# rpm doctor
# --------------------------------------------------------------------------


@app.command()
def doctor() -> None:
    """Check that RPM's environment and configuration are healthy."""
    import shutil
    import sys

    console.print("[bold]Repo Master doctor[/bold]\n")

    git_ok = shutil.which("git") is not None
    console.print(f"[{'green' if git_ok else 'red'}]{'✓' if git_ok else '✗'}[/] Git installed")

    py_ok = sys.version_info >= (3, 11)
    console.print(
        f"[{'green' if py_ok else 'red'}]{'✓' if py_ok else '✗'}[/] "
        f"Python 3.11+ ({sys.version.split()[0]})"
    )

    cfg_ok = config_exists()
    console.print(f"[{'green' if cfg_ok else 'red'}]{'✓' if cfg_ok else '✗'}[/] Config file exists")

    if not cfg_ok:
        console.print("\n[yellow]Run 'rpm init' to get started.[/yellow]")
        raise typer.Exit(code=1)

    try:
        cfg = load_config()
    except ConfigError as exc:
        console.print(f"[red]✗[/red] Config is invalid: {exc}")
        raise typer.Exit(code=1)

    console.print("[green]✓[/green] Config is valid YAML")

    missing = 0
    for repo in cfg.repositories:
        exists = Path(repo.path).exists()
        symbol = "✓" if exists else "✗"
        color = "green" if exists else "red"
        console.print(f"[{color}]{symbol}[/] {repo.name} -> {repo.path}")
        if not exists:
            missing += 1

    if missing:
        console.print(f"\n[yellow]{missing} repository path(s) not found.[/yellow]")
        raise typer.Exit(code=1)

    console.print("\n[green]Everything looks good.[/green]")


# --------------------------------------------------------------------------
# rpm pull
# --------------------------------------------------------------------------


@app.command()
def pull(
    except_repos: list[str] = typer.Option(
        None, "--except", help="Repository name(s) to exclude. Comma-separated or repeatable."
    ),
    only_repos: list[str] = typer.Option(
        None, "--only", help="Only process these repository name(s). Comma-separated or repeatable."
    ),
    group: Optional[str] = typer.Option(None, "--group", help="Only process repositories in this group."),
    yes_to_all: bool = typer.Option(
        False, "--yes-to-all", "-y", help="Automatically confirm every branch switch."
    ),
    dry_run: bool = typer.Option(False, "--dry-run", help="Show what would happen without changing anything."),
    quiet: bool = typer.Option(False, "--quiet", "-q", help="Minimal output."),
    verbose: bool = typer.Option(False, "--verbose", help="Verbose output."),
    log: bool = typer.Option(False, "--log", help="Write a detailed rpm.log file."),
    no_confirm: bool = typer.Option(
        False, "--no-confirm", help="Skip the initial 'ready to pull' confirmation."
    ),
) -> None:
    """Check out the default branch (with confirmation) and pull for every repo."""
    setup_logger(log)
    cfg = _load_or_exit()

    if not cfg.repositories:
        console.print("[yellow]No repositories configured yet. Use 'rpm add'.[/yellow]")
        raise typer.Exit(code=0)

    exclude = {n.lower() for n in parse_comma_separated(except_repos)}
    include_only = {n.lower() for n in parse_comma_separated(only_repos)}

    targets = []
    for repo in cfg.repositories:
        if exclude and (repo.name.lower() in exclude or any(a.lower() in exclude for a in repo.aliases)):
            continue
        if include_only and not (
            repo.name.lower() in include_only or any(a.lower() in include_only for a in repo.aliases)
        ):
            continue
        if group and repo.group != group:
            continue
        targets.append(repo)

    if not targets:
        console.print("[yellow]No repositories match the given filters.[/yellow]")
        raise typer.Exit(code=0)

    if not quiet and not no_confirm and cfg.git.confirm_before_pull and not dry_run:
        if not confirm_run(len(targets)):
            console.print("[yellow]Aborted.[/yellow]")
            raise typer.Exit(code=0)

    results = []
    yta = yes_to_all
    quit_early = False

    with timer() as t:
        for i, repo in enumerate(targets, start=1):
            if not quiet:
                console.print(f"\n[bold blue][{i}/{len(targets)}][/bold blue] {repo.name}")
            try:
                result, yta = process_repository(
                    repo, cfg.git, prompt_branch_switch, yta, dry_run=dry_run
                )
            except QuitRequested:
                quit_early = True
                break
            results.append(result)
            _print_result(result, quiet=quiet, verbose=verbose)

    _print_summary(results, t.elapsed, quit_early)

    if any(r.status == ProcessStatus.ERROR for r in results):
        raise typer.Exit(code=1)


def _print_result(result, quiet: bool, verbose: bool) -> None:
    if quiet:
        return
    if result.status == ProcessStatus.PULLED:
        console.print(f"[green]✓[/green] {result.message}")
    elif result.status == ProcessStatus.SKIPPED:
        console.print(f"[yellow]⊘[/yellow] {result.message}")
    else:
        console.print(f"[red]✗[/red] {result.message}")
    if verbose and result.starting_branch:
        detail = f"  [dim]branch: {result.starting_branch}"
        if result.switched_to:
            detail += f" -> {result.switched_to}"
        detail += f" ({result.duration_seconds:.2f}s)[/dim]"
        console.print(detail)


def _print_summary(results, elapsed: float, quit_early: bool) -> None:
    pulled = sum(1 for r in results if r.status == ProcessStatus.PULLED)
    skipped = sum(1 for r in results if r.status == ProcessStatus.SKIPPED)
    errors = sum(1 for r in results if r.status == ProcessStatus.ERROR)

    console.print("\n[bold]Completed[/bold]" + (" [yellow](quit early)[/yellow]" if quit_early else ""))
    console.print(f"Repositories processed: {len(results)}")
    console.print(f"[green]Pulled:[/green] {pulled}")
    console.print(f"[yellow]Skipped:[/yellow] {skipped}")
    console.print(f"[red]Errors:[/red] {errors}")
    console.print(f"Elapsed: {elapsed:.1f} seconds")


def _load_or_exit():
    try:
        return load_config()
    except ConfigError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1)


def _is_git_repository_root(path: Path) -> bool:
    return path.is_dir() and (path / ".git").exists()


if __name__ == "__main__":
    app()
