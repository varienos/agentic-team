"""Protocol checks using real local processes and disposable model stand-ins."""

import os
import sys
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from agentic_team import adapters
from agentic_team.cli import dispatch, parser
from agentic_team.driver import wait
from agentic_team.protocol import ProtocolError
from agentic_team.room import Room

FAKE = r"""
import json, sys
from pathlib import Path

data = json.loads(sys.stdin.read().split("ROOM DATA:\n", 1)[1])
member = data["member"]
action = data["action"]
messages = data["messages"]
assert Path.cwd().name == member
if action == "proposal":
    assert not messages
if action == "review":
    assert any(m["id"] == data["reply_to"] and m["from"] != member
               and m["type"] == "result" for m in messages)
answer = action + " by " + member
if action == "vote":
    answer = ("NO" if member == "gemini" else "YES") + "\nI checked the assignment."
if action == "result" and member == "claude":
    if not any(m["type"] == "reply" for m in messages):
        answer = "QUESTION gemini\nWhich edge case?"
    else:
        assert any(m["type"] == "reply" and m["from"] == "gemini" for m in messages)
if member == "claude":
    print(json.dumps({"result":answer}))
elif member == "gemini":
    print(json.dumps({"response":answer}))
else:
    print(answer)
"""


@pytest.fixture
def cli(tmp_path, monkeypatch):
    for provider in adapters.PROVIDERS:
        path = tmp_path / provider
        path.write_text(f"#!{sys.executable}\n{FAKE}")
        path.chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])
    cli_parser = parser()

    def run(*args):
        return dispatch(cli_parser.parse_args(["--project", str(tmp_path), *args, "--as", "codex"]))

    return run


def test_three_clients_deliberate_and_finish(cli, tmp_path):
    room = cli("start", "--auto", "claude,gemini", "Test a queue")["room"]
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
        "gemini",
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
    assert final["ballots"][0]["votes"] == {"codex": "yes", "gemini": "no", "claude": "yes"}
    directory = tmp_path / ".agentic-team" / room
    assert "test passed" in (directory / "result.md").read_text()
    assert (directory / "workspace/claude/result.md").read_text().strip() == "result by claude"
    with Room(tmp_path, room).transaction() as r:
        question = r.submitted("question")["claude"]
        assert r.submitted("reply")["gemini"]["reply_to"] == question["id"]


def test_mixed_no_impersonation_and_failure_resume(tmp_path, monkeypatch):
    room = Room.create(tmp_path, "host", "test", ["codex", "gemini"])
    room.join("manual")
    room.control("host", "go")
    calls = []

    def fake(name, prompt, cwd):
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
    assert calls == ["codex", "gemini"]
    room.control("host", "resume")
    assert wait(room, "host", 2)["action"] == "discussion"
    assert calls == ["codex", "gemini", "codex"]


def test_stop_during_inference_discards_stale_response(tmp_path, monkeypatch):
    room = Room.create(tmp_path, "host", "test", ["codex"])
    room.control("host", "go")
    room.post("host", "proposal", "A")
    started, release = Event(), Event()

    def fake(*args):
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
    monkeypatch.setattr(adapters, "invoke", lambda *_: "yes or no?")
    assert cli("wait", room)["action"] == "error"
    assert Room(tmp_path, room).status()["ballots"][0]["votes"] == {"codex": "yes"}
    monkeypatch.setattr(adapters, "invoke", lambda *_: "YES\nok")
    cli("resume", room)
    assert cli("wait", room)["action"] == "result"
    assert len(list((tmp_path / ".agentic-team" / room / "messages").glob("msg-*.json"))) == 7


def test_failed_cli_can_rejoin_manually_without_extra_vote(tmp_path, monkeypatch):
    room = Room.create(tmp_path, "host", "test", ["claude"])
    room.control("host", "go")
    room.post("host", "proposal", "A")

    def offline(*args):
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
    assert status["auto"] == [] and not status["failures"]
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
