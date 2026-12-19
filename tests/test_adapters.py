"""Exercise public adapter calls using only disposable local executables."""

import fcntl
import json
import subprocess
import sys
import time

import pytest

from agentic_team.adapters import PROVIDERS, AdapterError, check_provider, invoke


@pytest.fixture
def fake(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))

    def install(name, script):
        executable = tmp_path / name
        executable.write_text(f"#!{sys.executable}\n" + script)
        executable.chmod(0o700)

    return install


@pytest.mark.parametrize("name", PROVIDERS)
def test_stdio_and_read_only_args(fake, tmp_path, name):
    prompt = 'Ödeme 🎉\n$(touch unexpected) --unsafe "quoted"'
    output = '{"vote":"yes"}'
    fake(
        name,
        """
import json, pathlib, sys
request = sys.stdin.read()
pathlib.Path("trace").write_text(json.dumps([request, sys.argv[1:]]))
print("progress and private diagnostics", file=sys.stderr)
print({response!r})
""".format(
            response={
                "codex": output,
                "claude": json.dumps({"result": output, "is_error": False, "subtype": "success"}),
                "gemini": json.dumps({"response": output, "stats": {}}),
            }[name]
        ),
    )
    check_provider(name)
    assert not (tmp_path / "trace").exists()
    assert invoke(name, prompt, tmp_path) == output
    request, args = json.loads((tmp_path / "trace").read_text())
    assert request == prompt
    assert prompt not in args
    assert not (tmp_path / "unexpected").exists()
    if name == "codex":
        assert args[0] == "exec" and args[-1] == "-"
        assert args[args.index("--sandbox") + 1] == "read-only"
        assert "--ephemeral" in args and "--skip-git-repo-check" in args
    elif name == "claude":
        assert "-p" in args and "--strict-mcp-config" in args
        assert args[args.index("--tools") + 1] == ""
        assert "--no-session-persistence" in args
    else:
        assert "-p" in args and args[args.index("--approval-mode") + 1] == "plan"


def test_preflight_missing_and_unsupported(fake):
    with pytest.raises(AdapterError, match="not found"):
        check_provider("claude")
    with pytest.raises(AdapterError, match="Unsupported"):
        check_provider("/bin/sh")


def test_claude_returns_only_terminal_result_event(fake, tmp_path):
    output = json.dumps(
        [
            {"type": "system", "subtype": "init"},
            {"type": "assistant", "result": "private"},
            {"type": "result", "subtype": "success", "is_error": False, "result": "final"},
        ]
    )
    fake("claude", f"print({output!r})")
    assert invoke("claude", "prompt", tmp_path) == "final"


@pytest.mark.parametrize(
    ("name", "output"),
    [
        ("claude", '{"is_error":true,"result":"private"}'),
        ("claude", '{"subtype":"error_max_turns","result":"private"}'),
        ("claude", '["private"]'),
        ("claude", "[]"),
        ("claude", '[{"type":"assistant","result":"private"}]'),
        ("claude", '[{"type":"result","subtype":"success","is_error":true,"result":"private"}]'),
        ("gemini", '{"error":{"message":"private"},"response":"private"}'),
        ("gemini", "malformed private output"),
        ("gemini", '{"response":[]}'),
        ("codex", "  "),
    ],
)
def test_failed_response_is_not_an_answer(fake, tmp_path, name, output):
    fake(name, f"print({output!r})")
    with pytest.raises(AdapterError) as exc:
        invoke(name, "private prompt", tmp_path)
    assert "private" not in str(exc.value)


def test_exit_code_without_sensitive_logs(fake, tmp_path):
    fake(
        "codex",
        """
import sys
print(sys.stdin.read())
print("private logs", file=sys.stderr)
sys.exit(42)
""",
    )
    with pytest.raises(AdapterError, match="42") as exc:
        invoke("codex", "private prompt", tmp_path)
    assert "private" not in str(exc.value)


@pytest.mark.parametrize(
    ("name", "code", "stdout", "stderr", "hint"),
    [
        (
            "claude",
            1,
            json.dumps(
                [
                    {"type": "system", "subtype": "init"},
                    {
                        "type": "result",
                        "subtype": "success",
                        "is_error": True,
                        "result": "Failed to authenticate: OAuth session expired and could not be refreshed (private)",
                    },
                ]
            ),
            "private",
            "OAuth session expired",
        ),
        ("gemini", 55, "private", "not running in a trusted directory: private", "workspace trust"),
        (
            "gemini",
            1,
            "private",
            "at throwIneligibleOrProjectIdError (private)",
            "account eligibility",
        ),
        ("gemini", 1, "private", "unknown error private", "access and login"),
    ],
)
def test_known_errors_only_report_static_hints(fake, tmp_path, name, code, stdout, stderr, hint):
    fake(
        name, f"import sys; print({stdout!r}); print({stderr!r}, file=sys.stderr); sys.exit({code})"
    )
    with pytest.raises(AdapterError, match=hint) as exc:
        invoke(name, "private prompt", tmp_path)
    assert f"code {code}" in str(exc.value)
    assert "private" not in str(exc.value)


def test_timeout_kills_process_group(fake, tmp_path):
    fake(
        "gemini",
        """
import fcntl, pathlib, subprocess, sys
lock = open("worker.lock", "w")
fcntl.flock(lock, fcntl.LOCK_EX)
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(15)"], pass_fds=(lock.fileno(),))
pathlib.Path("ready").touch()
child.wait()
""",
    )
    with pytest.raises(AdapterError, match="timed out"):
        invoke("gemini", "prompt", tmp_path, timeout=1)
    assert (tmp_path / "ready").exists()
    # Process IDs can outlive exited children under a container's PID 1.
    with (tmp_path / "worker.lock").open() as lock:
        for _ in range(50):
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                time.sleep(0.02)
            else:
                return
    pytest.fail("worker subprocess left running")


def test_keyboard_interrupt_is_propagated_and_worker_reaped(fake, tmp_path, monkeypatch):
    fake("codex", "import time; time.sleep(5)")
    processes = []

    def interrupt(process, *args, **kwargs):
        processes.append(process)
        raise KeyboardInterrupt

    monkeypatch.setattr(subprocess.Popen, "communicate", interrupt)
    with pytest.raises(KeyboardInterrupt):
        invoke("codex", "prompt", tmp_path)
    assert processes[0].returncode < 0
