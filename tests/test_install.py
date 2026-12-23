import pytest

from agentic_team import install

HEADER = "---\nname: agentic-team\ndescription: Test\n---\n"
BODY = 'Send "café" to the team.\n\n---\nUse `wait`.'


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
        home / ".gemini/config/skills/agentic-team/SKILL.md",
    ]
    for client, path in zip(("codex", "claude", "antigravity"), paths):
        text = path.read_text()
        assert text.startswith(HEADER)
        assert f"`{client}`" in text and BODY in text
    assert "`antigravity`" in paths[0].read_text()
    assert not (home / ".gemini/commands/agentic-team.toml").exists()

    inodes = [path.stat().st_ino for path in paths]
    assert install.install_skills(home) == paths
    assert inodes == [path.stat().st_ino for path in paths]
    (home.parent / "SKILL.md").write_text(HEADER + "new version")
    install.install_skills(home)
    assert all("new version" in path.read_text() for path in paths)


def test_conflict_is_checked_before_writing_any_file(home):
    path = home / ".gemini/config/skills/agentic-team/SKILL.md"
    path.parent.mkdir(parents=True)
    path.write_text('prompt = "mine"')
    with pytest.raises(ValueError, match="overwrite"):
        install.install_skills(home)
    assert path.read_text() == 'prompt = "mine"'
    assert not (home / ".agents").exists()


def test_local_changes_are_protected(home):
    path = install.install_skills(home)[1]
    modified = path.read_text().replace("café", "feedback")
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


def test_claude_and_antigravity_sharing_one_directory_get_distinct_ids(home):
    claude = home / ".claude/skills"
    claude.mkdir(parents=True)
    agy = home / ".gemini/config/skills"
    agy.parent.mkdir(parents=True)
    agy.symlink_to(claude, target_is_directory=True)
    shared, first, second = install.install_skills(home)
    assert first.samefile(second)
    assert first.read_bytes() == shared.read_bytes()
    assert "Use your actual host" in second.read_text()
    assert "Your client is" not in first.read_text()
    assert install.install_skills(home) == [shared, first, second]


def test_install_uses_the_actual_skill_in_a_source_checkout(tmp_path):
    for path in install.install_skills(tmp_path):
        assert "name: agentic-team" in path.read_text()
        assert "--auto claude,antigravity" in path.read_text()


def test_legacy_command_is_archived_only_if_generated(home):
    path = home / ".gemini/commands/agentic-team.toml"
    path.parent.mkdir(parents=True)
    old = install._marked('prompt = "legacy"', path)
    path.write_text(old)
    install.install_skills(home)
    assert not path.exists()
    backup = path.with_suffix(".toml.disabled")
    assert backup.read_text() == old
    path.write_text(old.replace("legacy", "mine"))
    install.install_skills(home)
    assert path.read_text() == old.replace("legacy", "mine")
    assert backup.read_text() == old


def test_legacy_backup_conflict_stops_before_install(home):
    path = home / ".gemini/commands/agentic-team.toml"
    path.parent.mkdir(parents=True)
    old = install._marked('prompt = "legacy"', path)
    path.write_text(old)
    backup = path.with_suffix(".toml.disabled")
    backup.write_text("mine")
    with pytest.raises(ValueError, match="custom backup"):
        install.install_skills(home)
    assert path.read_text() == old and backup.read_text() == "mine"
    assert not (home / ".agents").exists()


def test_invalid_skill_parent_fails_before_first_write(home):
    config = home / ".gemini/config"
    config.parent.mkdir(parents=True)
    config.write_text("custom")
    with pytest.raises(ValueError, match="unsafe"):
        install.install_skills(home)
    assert config.read_text() == "custom"
    assert not (home / ".agents").exists() and not (home / ".claude").exists()


def test_looping_parent_symlink_stops_before_first_write(home):
    home.mkdir()
    (home / ".claude").symlink_to(".claude", target_is_directory=True)
    with pytest.raises(ValueError, match="unsafe"):
        install.install_skills(home)
    assert not (home / ".agents").exists()


def test_looping_legacy_directory_does_not_stop_installation(tmp_path):
    commands = tmp_path / ".gemini/commands"
    commands.parent.mkdir()
    commands.symlink_to(commands)
    assert all(path.is_file() for path in install.install_skills(tmp_path))
    assert commands.is_symlink()
