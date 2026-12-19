import tomllib

import pytest

from agentic_team import install

HEADER = "---\nname: agentic-team\ndescription: Test\n---\n"
BODY = 'Send "görüş" to the team.\n\n---\nUse `wait`.'


@pytest.fixture
def home(tmp_path, monkeypatch):
    (tmp_path / "SKILL.md").write_text(HEADER + BODY, encoding="utf-8")
    monkeypatch.setattr(install, "files", lambda _: tmp_path)
    return tmp_path / "home"


def test_install_three_clients_and_update(home):
    paths = install.install_skills(home)
    assert paths == [
        home / ".agents/skills/agentic-team/SKILL.md",
        home / ".claude/skills/agentic-team/SKILL.md",
        home / ".gemini/commands/agentic-team.toml",
    ]
    for client, path in zip(("codex", "claude"), paths):
        text = path.read_text()
        assert text.startswith(HEADER)
        assert f"`{client}`" in text and BODY in text
    assert "`gemini`" in paths[0].read_text()
    gemini = tomllib.loads(paths[-1].read_text())["prompt"]
    assert HEADER not in gemini
    assert "`gemini`" in gemini and BODY in gemini
    assert gemini.endswith("{{args}}")

    inodes = [path.stat().st_ino for path in paths]
    assert install.install_skills(home) == paths
    assert inodes == [path.stat().st_ino for path in paths]
    (home.parent / "SKILL.md").write_text(HEADER + "new version")
    install.install_skills(home)
    assert all("new version" in path.read_text() for path in paths)


def test_conflict_is_checked_before_writing_any_file(home):
    path = home / ".gemini/commands/agentic-team.toml"
    path.parent.mkdir(parents=True)
    path.write_text('prompt = "mine"')
    with pytest.raises(ValueError, match="overwrite"):
        install.install_skills(home)
    assert path.read_text() == 'prompt = "mine"'
    assert not (home / ".agents").exists()


def test_local_changes_are_protected(home):
    path = install.install_skills(home)[1]
    modified = path.read_text().replace("görüş", "feedback")
    path.write_text(modified)
    with pytest.raises(ValueError, match="overwrite"):
        install.install_skills(home)
    assert path.read_text() == modified


def test_dangling_symlink_is_protected(home):
    path = home / ".agents/skills/agentic-team/SKILL.md"
    path.parent.mkdir(parents=True)
    path.symlink_to(home / "elsewhere")
    with pytest.raises(ValueError, match="unsafe"):
        install.install_skills(home)
    assert path.is_symlink()
    assert not (home / "elsewhere").exists()


def test_invalid_source(home):
    (home.parent / "SKILL.md").write_text("missing header")
    with pytest.raises(ValueError, match="SKILL.md"):
        install.install_skills(home)
    assert not home.exists()


@pytest.mark.parametrize("directory", [".claude", ".claude/skills"])
def test_parent_symlink_within_home(home, directory):
    destination = home / "dotfiles"
    destination.mkdir(parents=True)
    link = home / directory
    link.parent.mkdir(exist_ok=True)
    link.symlink_to(destination, target_is_directory=True)
    paths = install.install_skills(home)
    assert all(p.is_file() for p in paths)
    assert paths[1].resolve().is_relative_to(destination)
    assert install.install_skills(home) == paths


def test_symlink_outside_home_rejected_before_any_install(home):
    home.mkdir()
    (home / ".claude").symlink_to(home.parent, target_is_directory=True)
    with pytest.raises(ValueError, match="unsafe"):
        install.install_skills(home)
    assert not (home / ".agents").exists()
