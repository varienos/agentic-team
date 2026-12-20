import sys

import pytest


@pytest.fixture
def fake(tmp_path, monkeypatch):
    """Use stand-ins only, even when real provider CLIs are installed on the host."""
    monkeypatch.setenv("PATH", str(tmp_path))
    # An absolute interpreter path in a shebang breaks for checkouts with spaces.
    (tmp_path / "python3").symlink_to(sys.executable)

    def install(name, script):
        executable = tmp_path / ("agy" if name == "antigravity" else name)
        executable.write_text("#!/usr/bin/env python3\n" + script)
        executable.chmod(0o700)

    return install
