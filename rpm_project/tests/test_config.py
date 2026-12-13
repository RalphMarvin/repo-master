from pathlib import Path

import pytest

from rpm.config import (
    ConfigError,
    add_repository,
    default_config,
    load_config,
    remove_repository,
    save_config,
)


def test_save_and_load_roundtrip(tmp_path: Path):
    cfg = default_config()
    add_repository(cfg, "api", "/repos/api", default_branch="main")
    path = tmp_path / "config.yaml"
    save_config(cfg, path)

    loaded = load_config(path)
    assert len(loaded.repositories) == 1
    assert loaded.repositories[0].name == "api"
    assert loaded.repositories[0].default_branch == "main"


def test_load_missing_file_raises(tmp_path: Path):
    with pytest.raises(ConfigError):
        load_config(tmp_path / "does_not_exist.yaml")


def test_add_duplicate_name_raises():
    cfg = default_config()
    add_repository(cfg, "api", "/repos/api")
    with pytest.raises(ConfigError):
        add_repository(cfg, "api", "/repos/api-2")


def test_remove_unknown_raises():
    cfg = default_config()
    with pytest.raises(ConfigError):
        remove_repository(cfg, "ghost")


def test_remove_repository_removes_only_match():
    cfg = default_config()
    add_repository(cfg, "api", "/repos/api")
    add_repository(cfg, "billing", "/repos/billing")
    remove_repository(cfg, "api")
    assert cfg.names() == ["billing"]


def test_invalid_pull_command_raises(tmp_path: Path):
    path = tmp_path / "config.yaml"
    path.write_text("repositories: []\ngit:\n  pull_command: bogus\n")
    with pytest.raises(ConfigError):
        load_config(path)
