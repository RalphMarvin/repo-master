"""Loading, saving, and mutating RPM's YAML configuration file."""

from __future__ import annotations

from pathlib import Path

import yaml

from rpm.models import GitSettings, PullCommandMode, Repository, RpmConfig
from rpm.utils import get_config_path


class ConfigError(Exception):
    """Raised when the configuration file is missing or invalid."""


def config_exists(path: Path | None = None) -> bool:
    path = path or get_config_path()
    return path.exists()


def default_config() -> RpmConfig:
    return RpmConfig(repositories=[], git=GitSettings())


def load_config(path: Path | None = None) -> RpmConfig:
    """Load configuration from disk, raising ConfigError if invalid/missing."""
    path = path or get_config_path()
    if not path.exists():
        raise ConfigError(
            f"Configuration file not found at {path}. Run 'rpm init' first."
        )

    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"Configuration file is not valid YAML: {exc}") from exc

    if not isinstance(raw, dict):
        raise ConfigError("Configuration file is malformed (expected a mapping).")

    repos_raw = raw.get("repositories") or []
    repositories: list[Repository] = []
    seen_names: set[str] = set()
    for item in repos_raw:
        if not isinstance(item, dict) or "name" not in item or "path" not in item:
            raise ConfigError(f"Invalid repository entry: {item!r}")
        name = str(item["name"])
        if name.lower() in seen_names:
            raise ConfigError(f"Duplicate repository name in config: {name}")
        seen_names.add(name.lower())
        repositories.append(
            Repository(
                name=name,
                path=str(item["path"]),
                default_branch=str(item.get("default_branch", "development")),
                group=item.get("group"),
                aliases=list(item.get("aliases", []) or []),
            )
        )

    git_raw = raw.get("git") or {}
    try:
        pull_mode = PullCommandMode(str(git_raw.get("pull_command", "origin")))
    except ValueError as exc:
        raise ConfigError(
            f"Invalid git.pull_command value: {git_raw.get('pull_command')!r}"
        ) from exc

    git_settings = GitSettings(
        pull_command=pull_mode,
        confirm_before_pull=bool(git_raw.get("confirm_before_pull", True)),
    )

    return RpmConfig(repositories=repositories, git=git_settings)


def save_config(config: RpmConfig, path: Path | None = None) -> Path:
    """Persist configuration to disk as YAML, creating parent dirs as needed."""
    path = path or get_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)

    data = {
        "repositories": [
            {
                "name": repo.name,
                "path": repo.path,
                "default_branch": repo.default_branch,
                **({"group": repo.group} if repo.group else {}),
                **({"aliases": repo.aliases} if repo.aliases else {}),
            }
            for repo in config.repositories
        ],
        "git": {
            "pull_command": config.git.pull_command.value,
            "confirm_before_pull": config.git.confirm_before_pull,
        },
    }

    path.write_text(
        yaml.safe_dump(data, sort_keys=False, default_flow_style=False),
        encoding="utf-8",
    )
    return path


def add_repository(
    config: RpmConfig,
    name: str,
    repo_path: str,
    default_branch: str = "development",
    group: str | None = None,
) -> RpmConfig:
    if config.find(name) is not None:
        raise ConfigError(f"A repository named '{name}' already exists.")
    config.repositories.append(
        Repository(name=name, path=repo_path, default_branch=default_branch, group=group)
    )
    return config


def remove_repository(config: RpmConfig, name: str) -> RpmConfig:
    repo = config.find(name)
    if repo is None:
        raise ConfigError(f"No repository named '{name}' found.")
    config.repositories = [r for r in config.repositories if r is not repo]
    return config
