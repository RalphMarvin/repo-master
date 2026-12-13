# Repo Master (RPM)

A lightweight, cross-platform CLI tool that automates the repetitive
"check branch, switch to development, pull" workflow across many Git
repositories at once.

## Install

```bash
pipx install .
# or, for local development:
pip install -e ".[dev]"
```

## Quick start

```bash
rpm init                                   # create config at the platform default location
cd /path/to/ecommerce-project
rpm add                                    # register current Git repository by folder name
rpm add customer-api /path/to/customer-api --branch main
rpm list                                   # see what's configured
rpm remove                                 # remove current repository (asks for confirmation)
rpm pull                                   # run the checkout + pull workflow
```

## Commands

| Command | Description |
|---|---|
| `rpm init` | Create a fresh configuration file |
| `rpm add [<name> <path>]` | Add the current Git repository or a named repository (`--branch`, `--group`) |
| `rpm remove [<name>]` | Remove the current repository or one by name (always confirms) |
| `rpm list` | List configured repositories |
| `rpm pull` | Run the checkout + pull workflow |
| `rpm config` | View current configuration |
| `rpm doctor` | Diagnose environment/config problems |

## `rpm pull` options

- `--except a,b` / `--except a --except b` — exclude repositories
- `--only a,b` — only process these repositories
- `--group backend` — only process repositories in a group
- `--yes-to-all` / `-y` — auto-confirm every branch switch
- `--dry-run` — show what would happen, change nothing
- `--quiet` / `--verbose` — control output detail
- `--log` — write a timestamped `rpm.log`
- `--no-confirm` — skip the initial "ready to pull?" prompt

## Safety

RPM never force-checks-out, stashes, resets `--hard`, or cleans your
working tree. If a repository has local changes that would block a
checkout, RPM reports it and moves on to the next repository instead of
discarding your work.

## Config file location

- Windows: `%APPDATA%/rpm/config.yaml`
- macOS / Linux: `~/.config/rpm/config.yaml`

## Project layout

```
rpm/
    cli.py          # Typer CLI commands
    config.py        # load/save YAML config
    git_service.py    # safe wrapper around GitPython/git
    repository.py     # per-repo checkout+pull orchestration
    prompts.py        # interactive Y/N/A/S/Q prompt
    logger.py          # optional --log file logging
    models.py         # dataclasses/enums
    utils.py          # cross-platform path + misc helpers
tests/
```

## Roadmap

`rpm fetch`, `rpm checkout <branch>`, `rpm status`, `rpm sync`, `rpm exec`,
parallel execution, an interactive TUI, worktree support, and a plugin
system are natural next additions on top of this architecture.
