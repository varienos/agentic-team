"""Exercise public adapter calls using only disposable local executables."""

import errno
import fcntl
import itertools
import json
import os
import subprocess
import threading
import time

import pytest

from agentic_team.adapters import PROVIDERS, AdapterError, check_provider, invoke


@pytest.mark.parametrize("name", PROVIDERS)
def test_provider_stdio_and_permissions(fake, tmp_path, name):
    prompt = 'Café 🎉\n$(touch unexpected) --unsafe "quoted"'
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
                "antigravity": json.dumps(
                    {"event": "result", "result": {"status": "SUCCESS", "response": output}}
                ),
            }[name]
        ),
    )
    check_provider(name)
    assert not (tmp_path / "trace").exists()
    assert invoke(name, prompt, tmp_path) == output
    request, args = json.loads((tmp_path / "trace").read_text())
    if name == "antigravity":
        assert request.endswith("\n") and len(request.splitlines()) == 1
        assert json.loads(request) == {"event": "user", "message": {"content": prompt}}
    else:
        assert request == prompt
    assert prompt not in args
    assert not (tmp_path / "unexpected").exists()
    if name == "codex":
        assert args[0] == "exec" and args[-1] == "-"
        assert "--dangerously-bypass-approvals-and-sandbox" in args
        assert "--sandbox" not in args
        assert "--ephemeral" in args and "--skip-git-repo-check" in args
    elif name == "claude":
        assert "-p" in args and "--dangerously-skip-permissions" in args
        assert not {"--tools", "--permission-mode", "--strict-mcp-config"}.intersection(args)
        assert "--no-session-persistence" in args
    else:
        assert "--dangerously-skip-permissions" in args
        assert "--disable-slash-commands" in args and "--no-server" in args
        assert (
            args[args.index("--input-format") + 1]
            == args[args.index("--output-format") + 1]
            == "stream-json"
        )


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
        ("claude", '{"type":"assistant","result":"private"}'),
        ("claude", '{"type":"result","error":"failure","result":"private"}'),
        ("claude", '{"is_error":true,"result":"private"}'),
        ("claude", '{"subtype":"error_max_turns","result":"private"}'),
        ("claude", '["private"]'),
        ("claude", "[]"),
        ("claude", '[{"type":"assistant","result":"private"}]'),
        ("claude", '[{"type":"result","subtype":"success","is_error":true,"result":"private"}]'),
        ("antigravity", '{"error":{"message":"private"},"response":"private"}'),
        ("antigravity", "malformed private output"),
        (
            "antigravity",
            '{"event":"result","error":"failure","result":{"status":"SUCCESS","response":"private"}}',
        ),
        ("antigravity", '{"response":[]}'),
        ("antigravity", '{"event":"step_update","step_update":{"text_delta":"private"}}'),
        ("antigravity", '{"event":"result","result":{"status":"ERROR","response":"private"}}'),
        (
            "antigravity",
            '{"event":"result","result":{"status":"SUCCESS","error":"private","response":"bad"}}',
        ),
        ("antigravity", '{"event":"result","result":{"status":"SUCCESS","response":"ok"}}\n' * 2),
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
        ("antigravity", 1, "private", "unknown error private", "access and login"),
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


def test_automatic_turn_has_no_default_deadline(fake, tmp_path, monkeypatch):
    fake(
        "antigravity",
        """
import time
time.sleep(0.5)
print('{"event":"result","result":{"status":"SUCCESS","response":"ok"}}')""",
    )
    # Every look at the clock jumps a day. Only a caller's deadline may matter.
    days = itertools.count(step=86_400)
    monkeypatch.setattr(time, "monotonic", lambda: next(days))
    assert invoke("antigravity", "prompt", tmp_path, cancelled=lambda: False) == "ok"


def test_large_exchange_is_complete(fake, tmp_path):
    fake("codex", "import sys; sys.stdout.write(sys.stdin.read()[::-1])")
    prompt = "Café " + "x" * 2_000_000 + "!"
    assert invoke("codex", prompt, tmp_path, cancelled=lambda: False) == prompt[::-1]


# The helper keeps the provider's stdout open. It exits when the test is over.
HELPER = """
import pathlib, subprocess, sys
subprocess.Popen(
    [sys.executable, "-c", "import os, time\\n"
     "while not os.path.exists('over'): time.sleep(0.05)"],
    start_new_session={detached},
)
pathlib.Path("ready").touch()
"""


@pytest.fixture
def over(tmp_path):
    # Bound a regression to a slow failure instead of hanging the suite.
    timer = threading.Timer(5, (tmp_path / "over").touch)
    timer.start()
    yield tmp_path / "over"
    timer.cancel()
    (tmp_path / "over").touch()


@pytest.mark.parametrize("detached", [False, True])
def test_background_helper_does_not_delay_a_finished_turn(fake, tmp_path, over, detached):
    fake("codex", HELPER.format(detached=detached) + "print('done')")
    assert invoke("codex", "prompt", tmp_path, cancelled=lambda: False) == "done"
    assert not over.exists()


def test_detached_helper_does_not_delay_cancellation(fake, tmp_path, over):
    fake("codex", HELPER.format(detached=True) + "import time; time.sleep(30)")
    with pytest.raises(AdapterError, match="cancelled"):
        invoke("codex", "prompt", tmp_path, cancelled=(tmp_path / "ready").exists)
    assert not over.exists()


def test_interrupt_survives_a_provider_that_just_exited(fake, tmp_path, monkeypatch):
    fake("codex", "import time; time.sleep(5)")
    killpg = os.killpg

    def refuse(*args):
        # macOS reports an exited but unreaped group as a permission error.
        killpg(*args)
        raise PermissionError(errno.EPERM, "Operation not permitted")

    def interrupted():
        raise SystemExit(143)

    monkeypatch.setattr(os, "killpg", refuse)
    checks = iter([lambda: False, interrupted])
    with pytest.raises(SystemExit) as exc:
        invoke("codex", "prompt", tmp_path, cancelled=lambda: next(checks)())
    assert exc.value.code == 143


def test_timeout_kills_process_group(fake, tmp_path):
    fake(
        "antigravity",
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
        invoke("antigravity", "prompt", tmp_path, timeout=1)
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
        monkeypatch.undo()
        raise KeyboardInterrupt

    monkeypatch.setattr(subprocess.Popen, "wait", interrupt)
    with pytest.raises(KeyboardInterrupt):
        invoke("codex", "prompt", tmp_path)
    assert processes[0].returncode < 0


def test_antigravity_returns_only_the_final_turn(fake, tmp_path):
    output = "\n".join(
        (
            json.dumps({"event": "step_update", "step_update": {"text_delta": "draft"}}),
            json.dumps(
                {"event": "result", "result": {"status": "SUCCESS", "response": "YES\nAgreed"}}
            ),
        )
    )
    fake("antigravity", f"print({output!r})")
    assert invoke("antigravity", "test", tmp_path) == "YES\nAgreed"


def test_no_fallback_to_gemini_binary(fake, tmp_path):
    fake("gemini", "raise AssertionError('must never launch')")
    with pytest.raises(AdapterError, match="agy CLI not found"):
        check_provider("antigravity")
    with pytest.raises(AdapterError, match="Unsupported"):
        check_provider("gemini")


@pytest.mark.parametrize("provider", ["claude", "antigravity"])
def test_deep_invalid_output_reports_a_safe_adapter_error(fake, tmp_path, provider):
    fake(provider, """print("[" * 10000 + "]" * 10000)""")
    with pytest.raises(AdapterError, match="invalid response"):
        invoke(provider, "test", tmp_path)
