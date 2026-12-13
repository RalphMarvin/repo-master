from typer.testing import CliRunner

from rpm import __version__
from rpm import cli
from rpm.config import add_repository, default_config


runner = CliRunner()


def test_root_help_shows_banner_and_version():
    result = runner.invoke(cli.app, ["--help"])

    assert result.exit_code == 0
    assert " ____   ____   __  __" in result.output
    assert f"Repo Master v{__version__}" in result.output


def test_add_current_git_repository_uses_folder_name(tmp_path, monkeypatch):
    repo_path = tmp_path / "sample-project"
    (repo_path / ".git").mkdir(parents=True)
    monkeypatch.chdir(repo_path)
    config = default_config()
    monkeypatch.setattr(cli, "_load_or_exit", lambda: config)
    monkeypatch.setattr(cli, "save_config", lambda _: None)

    result = runner.invoke(cli.app, ["add"])

    assert result.exit_code == 0
    assert len(config.repositories) == 1
    assert config.repositories[0].name == "sample-project"
    assert config.repositories[0].path == str(repo_path.resolve())


def test_add_rejects_non_git_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(cli.app, ["add"])

    assert result.exit_code == 1
    assert "not a Git repository root" in result.output


def test_remove_current_repository_confirms_and_removes(tmp_path, monkeypatch):
    repo_path = tmp_path / "sample-project"
    repo_path.mkdir()
    monkeypatch.chdir(repo_path)
    config = default_config()
    add_repository(config, "sample-project", str(repo_path))
    monkeypatch.setattr(cli, "_load_or_exit", lambda: config)
    monkeypatch.setattr(cli, "save_config", lambda _: None)

    result = runner.invoke(cli.app, ["remove"], input="y\n")

    assert result.exit_code == 0
    assert "Remove repository 'sample-project'?" in result.output
    assert config.repositories == []


def test_remove_name_can_be_declined(tmp_path, monkeypatch):
    config = default_config()
    add_repository(config, "sample-project", str(tmp_path))
    monkeypatch.setattr(cli, "_load_or_exit", lambda: config)
    monkeypatch.setattr(cli, "save_config", lambda _: None)

    result = runner.invoke(cli.app, ["remove", "sample-project"], input="n\n")

    assert result.exit_code == 0
    assert "Remove repository 'sample-project'?" in result.output
    assert len(config.repositories) == 1


def test_no_arguments_shows_banner_and_version():
    result = runner.invoke(cli.app)

    assert result.exit_code == 2
    assert " ____   ____   __  __" in result.output
    assert f"Repo Master v{__version__}" in result.output
