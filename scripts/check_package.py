"""Build from source, install the wheel in isolation and exercise its public CLI."""

import json
import subprocess
import sys
import tarfile
import tempfile
import venv
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check(work: Path) -> None:
    subprocess.run(
        ["uv", "build", "--python", sys.executable, "--out-dir", work], cwd=ROOT, check=True
    )
    (archive,) = work.glob("*.tar.gz")
    (wheel,) = work.glob("*.whl")
    with tarfile.open(archive) as source:
        names = {name.split("/", 1)[-1] for name in source.getnames()}
        assert "skills/agentic-team/SKILL.md" in names
        assert not any(n.startswith(("tasks/", "docs/reviews/", ".agentic-team/")) for n in names)
    skill = (ROOT / "skills/agentic-team/SKILL.md").read_bytes()
    with zipfile.ZipFile(wheel) as package:
        assert package.read("agentic_team/SKILL.md") == skill
        assert any(name.endswith(".dist-info/licenses/LICENSE") for name in package.namelist())

    env_dir = work / "venv"
    venv.EnvBuilder(symlinks=True, with_pip=False).create(env_dir)
    binary = env_dir / "bin"
    subprocess.run(
        ["uv", "pip", "install", "--offline", "--python", binary / "python", wheel], check=True
    )
    home = work / "home"
    home.mkdir()
    # No provider binaries, credentials or user skills are needed by this check.
    env = {"HOME": str(home), "PATH": str(binary), "PYTHONUTF8": "1"}

    def run(*args):
        return subprocess.check_output(args, cwd=work, env=env, encoding="utf-8")

    version = run("agentic-team", "--version").strip()
    assert version == "agentic-team " + wheel.name.split("-")[1]
    installed = json.loads(run("agentic-team", "install"))["installed"]
    assert len(installed) == 3
    for name in installed:
        path = Path(name)
        assert path.resolve().is_relative_to(home.resolve())
        assert "name: agentic-team" in path.read_text(encoding="utf-8")
    report = run("python", ROOT / "examples/offline_room.py")
    assert "## Verification" in report and "tester: yes" in report
    print(f"{version} passed the installed CLI, skill and offline room checks.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="agentic-package-") as tmp:
        check(Path(tmp))
