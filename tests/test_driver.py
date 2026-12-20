"""Protocol checks using real local processes and disposable model stand-ins."""

import fcntl
import json
import os
import signal
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from agentic_team import adapters
from agentic_team.cli import dispatch, parser
from agentic_team.driver import run_one, wait
from agentic_team.protocol import ProtocolError
from agentic_team.room import Room

FAKE = r"""
import json, sys
from pathlib import Path

request = sys.stdin.read()
if Path(sys.argv[0]).name == "agy":
    assert "--dangerously-skip-permissions" in sys.argv
    request = json.loads(request)["message"]["content"]
data = json.loads(request.split("ROOM DATA:\n", 1)[1])
member = data["member"]
action = data["action"]
messages = data["messages"]
assert Path.cwd().name == member
assert Path.cwd().parents[3] == Path(data["project"])
if member == "codex":
    assert "--dangerously-bypass-approvals-and-sandbox" in sys.argv
    assert "--sandbox" not in sys.argv
else:
    assert "--dangerously-skip-permissions" in sys.argv
assert "Use tools only within" in request
if action == "proposal":
    assert not messages
if action == "review":
    assert any(m["id"] == data["reply_to"] and m["from"] != member
               and m["type"] == "result" for m in messages)
answer = action + " by " + member
if action == "vote":
    answer = ("NO" if member == "antigravity" else "YES") + "\nI checked the assignment."
if action == "result" and member == "claude":
    if not any(m["type"] == "reply" for m in messages):
        answer = "QUESTION antigravity\nWhich edge case?"
    else:
        assert any(m["type"] == "reply" and m["from"] == "antigravity" for m in messages)
if member == "claude":
    print(json.dumps({"result":answer}))
elif member == "antigravity":
    print(json.dumps({"event":"result","result":{"status":"SUCCESS","response":answer}}))
else:
    print(answer)
"""


@pytest.fixture
def cli(tmp_path, monkeypatch):
    for provider in adapters.PROVIDERS:
        path = tmp_path / ("agy" if provider == "antigravity" else provider)
        path.write_text(f"#!{sys.executable}\n{FAKE}")
        path.chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])
    cli_parser = parser()

    def run(*args):
        return dispatch(cli_parser.parse_args(["--project", str(tmp_path), *args, "--as", "codex"]))

    return run


def test_three_clients_deliberate_and_finish(cli, tmp_path):
    opened = cli("start", "--auto", "claude,antigravity", "Test a queue")
    assert opened["yolo"] == ["claude", "antigravity"]
    room = opened["room"]
    cli("go", room)
    assert cli("wait", room)["action"] == "proposal"
    cli("send", room, "proposal", "FIFO")
    peer = cli("wait", room)
    assert peer["action"] == "discussion"
    cli("send", room, "discussion", "Consider empty inputs", "--reply-to", peer["reply_to"])
    assert cli("wait", room)["action"] == "draft"
    cli(
        "draft",
        room,
        "1",
        "FIFO",
        "--assign",
        "codex",
        "combine",
        "--assign",
        "claude",
        "implement",
        "--assign",
        "antigravity",
        "test",
    )
    cli("vote", room, "1", "yes", "Handles empty queues")
    assert cli("wait", room)["context"] == {"assignment": "combine"}
    cli("send", room, "result", "Integration plan")
    review = cli("wait", room)
    assert review["action"] == "review"
    assert not any(m["type"] in ("question", "reply") for m in review["messages"])
    cli("send", room, "review", "ok", "--reply-to", review["reply_to"])
    assert cli("wait", room)["action"] == "finish"
    final = cli("finish", room, "Done", "--evidence", "test passed")
    assert final["phase"] == "complete"
    assert final["ballots"][0]["votes"] == {"codex": "yes", "antigravity": "no", "claude": "yes"}
    directory = tmp_path / ".agentic-team" / room
    assert "test passed" in (directory / "result.md").read_text()
    assert (directory / "workspace/claude/result.md").read_text().strip() == "result by claude"
    with Room(tmp_path, room).transaction() as r:
        question = r.submitted("question")["claude"]
        assert r.submitted("reply")["antigravity"]["reply_to"] == question["id"]


def test_mixed_no_impersonation_and_failure_resume(tmp_path, monkeypatch):
    room = Room.create(tmp_path, "host", "test", ["codex", "antigravity"])
    room.join("manual")
    room.control("host", "go")
    calls = []

    def fake(name, prompt, cwd, *, yolo):
        calls.append(name)
        if calls == ["codex"]:
            raise adapters.AdapterError("offline")
        return "contribution"

    monkeypatch.setattr(adapters, "invoke", fake)
    with pytest.raises(ProtocolError):
        room.post("codex", "proposal", "fake")
    for name in ("host", "manual"):
        room.post(name, "proposal", "test")
    assert wait(room, "manual", 0)["action"] == "wait"
    assert not calls
    assert wait(room, "host", 2)["failures"] == {"codex": "offline"}
    assert wait(room, "host", 2)["action"] == "error"
    assert calls == ["codex", "antigravity"]
    room.control("host", "resume")
    assert wait(room, "host", 2)["action"] == "discussion"
    assert calls == ["codex", "antigravity", "codex"]


def test_stop_during_inference_discards_stale_response(tmp_path, monkeypatch):
    room = Room.create(tmp_path, "host", "test", ["codex"])
    room.control("host", "go")
    room.post("host", "proposal", "A")
    started, release = Event(), Event()

    def fake(*args, yolo):
        started.set()
        assert release.wait(5)
        return "stale"

    monkeypatch.setattr(adapters, "invoke", fake)
    with ThreadPoolExecutor() as pool:
        future = pool.submit(wait, room, "host", 3)
        assert started.wait(3)
        room.control("host", "stop")
        release.set()
        assert future.result()["action"] == "stopped"
    assert room.status()["message_count"] == 1


def test_bad_vote_is_not_approval_and_resume_retries_only_it(cli, tmp_path, monkeypatch):
    cli("start", "--auto", "claude", "test")
    room = "AT-001"
    cli("go", room)
    cli("send", room, "proposal", "A")
    cli("send", room, "discussion", "ok", "--reply-to", cli("wait", room)["reply_to"])
    assert cli("wait", room)["action"] == "draft"
    cli("draft", room, "1", "A", "--assign", "claude", "A", "--assign", "codex", "B")
    cli("vote", room, "1", "yes", "ok")
    monkeypatch.setattr(adapters, "invoke", lambda *_, yolo: "yes or no?")
    assert cli("wait", room)["action"] == "error"
    assert Room(tmp_path, room).status()["ballots"][0]["votes"] == {"codex": "yes"}
    monkeypatch.setattr(adapters, "invoke", lambda *_, yolo: "YES\nok")
    cli("resume", room)
    assert cli("wait", room)["action"] == "result"
    assert len(list((tmp_path / ".agentic-team" / room / "messages").glob("msg-*.json"))) == 7


def test_failed_cli_can_rejoin_manually_without_extra_vote(tmp_path, monkeypatch):
    room = Room.create(tmp_path, "host", "test", ["claude"])
    room.control("host", "go")
    room.post("host", "proposal", "A")

    def offline(*args, yolo):
        raise adapters.AdapterError("login required")

    monkeypatch.setattr(adapters, "invoke", offline)
    with pytest.raises(ProtocolError):
        room.join("claude")
    assert wait(room, "host", 2)["action"] == "error"
    room.join("claude")
    assert wait(room, "claude", 0)["messages"] == []
    room.post("claude", "proposal", "B")
    status = room.status()
    assert status["members"] == ["host", "claude"]
    assert status["auto"] == status["yolo"] == [] and not status["failures"]
    assert status["phase"] == "discuss"


def test_stdin_does_not_truncate_task_at_whitespace_boundary(cli, monkeypatch, tmp_path):
    import io

    monkeypatch.setattr(sys, "stdin", io.StringIO("x" * 64000 + "\nDo not publish."))
    with pytest.raises(ProtocolError, match="64000"):
        cli("start")
    assert not (tmp_path / ".agentic-team").exists()
    monkeypatch.setattr(sys, "stdin", io.StringIO("a" * 64000 + "\n"))
    result = cli("start")
    assert Room(tmp_path, result["room"]).task() == "a" * 64000


@pytest.fixture
def executing(tmp_path, monkeypatch):
    room = Room.create(tmp_path, "host", "task", ["claude"])
    room.join("manual")
    room.control("host", "go")
    responses = iter(["proposal", "review", "YES\nOK"])
    monkeypatch.setattr(adapters, "invoke", lambda *_, yolo: next(responses))
    for name in ("host", "manual"):
        room.post(name, "proposal", "idea")
    run_one(room, "host")
    for name in ("host", "manual"):
        room.post(name, "discussion", "ok", reply_to=wait(room, name, 0)["reply_to"])
    run_one(room, "host")
    room.post(
        "host",
        "assignment",
        "plan",
        revision=1,
        assignments={n: "work" for n in room.status()["members"]},
    )
    for name in ("host", "manual"):
        room.post(name, "vote", "reason", revision=1, choice="yes")
    run_one(room, "host")
    return room


def test_incoming_question_preserves_inflight_work(executing, monkeypatch):
    room = executing
    calls = []

    def invoke(name, prompt, cwd, *, yolo):
        action = json.loads(prompt.split("ROOM DATA:\n", 1)[1])["action"]
        calls.append(action)
        if action == "result":
            room.post("manual", "question", "why?", to="claude")
            return "work product"
        return "reply"

    monkeypatch.setattr(adapters, "invoke", invoke)
    for _ in range(3):
        run_one(room, "host")
    assert calls == ["result", "reply"]
    with room.transaction() as r:
        assert r.submitted("result")["claude"]["content"] == "work product"
        assert not r.questions and not r.state["failures"]


def test_automatic_question_queues_behind_private_question(executing, monkeypatch):
    room = executing
    first = room.post("manual", "question", "private", to="host")

    def invoke(name, prompt, cwd, *, yolo):
        assert "private" not in [
            m["content"] for m in json.loads(prompt.split("ROOM DATA:\n", 1)[1])["messages"]
        ]
        return "QUESTION host\nnext"

    monkeypatch.setattr(adapters, "invoke", invoke)
    run_one(room, "host")
    assert not room.status()["failures"]
    assert wait(room, "host", 0)["reply_to"] == first["id"]
    room.post("host", "reply", "ok", to="manual", reply_to=first["id"])
    second = wait(room, "host", 0)
    assert second["action"] == "reply" and second["to"] == "claude"
    room.post("host", "reply", "ok", to="claude", reply_to=second["reply_to"])
    assert room.status()["actions"]["claude"] == "result"


def test_unicode_error_stops_repeated_provider_calls(tmp_path, monkeypatch):
    room = Room.create(tmp_path, "host", "task", ["claude"])
    room.control("host", "go")
    room.post("host", "proposal", "idea")
    calls = []

    def invoke(*args, yolo):
        calls.append(True)
        return "\ud83d"

    monkeypatch.setattr(adapters, "invoke", invoke)
    for _ in range(2):
        assert wait(room, "host", 1)["failures"] == {"claude": "Invalid UTF-8 text"}
    assert len(calls) == 1


def test_large_wait_shows_turn_before_history(tmp_path):
    room = Room.create(tmp_path, "host", "x" * 4000)
    room.join("peer")
    room.control("host", "go")
    room.post("host", "proposal", "x" * 4000)
    room.post("peer", "proposal", "y" * 4000)
    head = json.dumps(wait(room, "host", 0))[:512]
    assert '"action": "discussion"' in head and '"reply_to": "msg-000002"' in head


@pytest.mark.parametrize(
    "command",
    [
        "send AT-001 proposal",
        "vote AT-001 1 yes",
        "draft AT-001 1 --assign me work",
        "finish AT-001 --evidence ok",
        "skip AT-001 peer",
    ],
)
def test_as_before_and_after_text(command):
    for args in (["--as", "me", "text"], ["text", "--as", "me"]):
        assert parser().parse_args(command.split() + args).content == "text"
    with pytest.raises(SystemExit):
        parser().parse_args(command.split() + ["--as", "me", "first", "extra"])


@pytest.mark.parametrize("sig", [signal.SIGHUP, signal.SIGTERM])
def test_interrupted_wait_reaps_provider(tmp_path, sig):
    room = Room.create(tmp_path, "host", "test", ["codex"])
    room.control("host", "go")
    room.post("host", "proposal", "idea")
    marker = tmp_path / "lock"
    fake = tmp_path / "codex"
    fake.write_text(f"""#!{sys.executable}
import os, fcntl, time
f=open({str(marker)!r},"w")
fcntl.flock(f,fcntl.LOCK_EX)
print(os.getpid(),file=f,flush=True)
time.sleep(10)
""")
    fake.chmod(0o700)
    with subprocess.Popen(
        [
            sys.executable,
            "-m",
            "agentic_team.cli",
            "--project",
            str(tmp_path),
            "wait",
            room.path.name,
            "--as",
            "host",
        ],
        env={**os.environ, "PATH": str(tmp_path), "PYTHONPATH": os.path.abspath("src")},
    ) as process:
        try:
            for _ in range(200):
                if marker.exists() and marker.read_text():
                    break
                time.sleep(0.02)
            assert marker.read_text()
            process.send_signal(sig)
            assert process.wait(timeout=3) == 128 + sig
            with marker.open() as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            assert room.status()["message_count"] == 1
        finally:
            if process.poll() is None:
                process.kill()
            if marker.exists() and marker.read_text():
                with marker.open() as lock:
                    try:
                        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError:
                        os.kill(int(marker.read_text()), signal.SIGKILL)


def test_skip_offline_automatic_member_through_cli(cli, tmp_path, monkeypatch):
    status = cli("start", "--join-timeout", "300", "--auto", "claude", "sample")
    room_id = status["room"]
    assert status["starts_at"] == status["last_join"] + 300
    room = Room(tmp_path, room_id)
    room.join("peer")
    cli("go", room_id)
    cli("send", room_id, "proposal", "plan")
    room.post("peer", "proposal", "peer plan")

    def offline(*args, yolo):
        raise adapters.AdapterError("offline")

    monkeypatch.setattr(adapters, "invoke", offline)
    assert cli("wait", room_id)["action"] == "error"
    updated = cli("skip", room_id, "claude", "unavailable")
    assert updated["failures"] == {}
    assert updated["actions"]["claude"] == "skipped"
    assert cli("wait", room_id)["action"] == "discussion"
    with pytest.raises(ProtocolError):
        room.join("claude")


def test_automatic_alias_resolves_to_one_member(cli):
    assert cli("start", "--auto", "agy", "test")["auto"] == ["antigravity"]
    with pytest.raises(ProtocolError, match="Duplicate"):
        cli("start", "--auto", "agy,antigravity", "test")


@pytest.mark.parametrize("host", adapters.PROVIDERS)
def test_yolo_follows_the_two_automatic_peers_only(cli, tmp_path, host):
    peers = [member for member in adapters.PROVIDERS if member != host]
    args = ["--project", str(tmp_path), "start", "--as", host, "--auto", ",".join(peers), "test"]
    opened = dispatch(parser().parse_args(args))
    room = Room(tmp_path, opened["room"])
    room.join("observer")
    assert room.status()["yolo"] == peers
    room.control(host, "go")
    for _ in peers:
        run_one(room, host)
    assert not room.status()["failures"]
    with room.transaction() as r:
        assert set(r.submitted("proposal")) == set(peers)


@pytest.mark.parametrize("member", ["claude", "codex"])
def test_legacy_room_does_not_gain_tool_permissions(tmp_path, monkeypatch, member):
    room = Room.create(tmp_path, "host", "test", [member])
    path = room.path / "room.json"
    state = json.loads(path.read_text())
    del state["yolo"]
    path.write_text(json.dumps(state))
    assert room.status()["yolo"] == []
    binary = tmp_path / member
    binary.write_text(f"""#!{sys.executable}
import sys
assert "--dangerously-skip-permissions" not in sys.argv
assert "--dangerously-bypass-approvals-and-sandbox" not in sys.argv
assert "Do not call tools" in sys.stdin.read()
if "{member}" == "claude":
    assert sys.argv[sys.argv.index("--tools") + 1] == ""
    assert "--strict-mcp-config" in sys.argv
    print('{{"result":"reply"}}')
else:
    assert sys.argv[sys.argv.index("--sandbox") + 1] == "read-only"
    print("reply")
""")
    binary.chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path))
    room.control("host", "go")
    run_one(room, "host")
    assert not room.status()["failures"]
    assert room.status()["actions"][member] == "wait"
