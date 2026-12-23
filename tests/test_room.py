import json
import multiprocessing
import subprocess

import pytest

from agentic_team import adapters
from agentic_team.driver import run_one, wait
from agentic_team.protocol import ProtocolError
from agentic_team.room import Room


@pytest.fixture
def room(tmp_path):
    return Room.create(tmp_path, "codex", "Design a queue")


def _parallel(room, target, members):
    ctx = multiprocessing.get_context("spawn")
    gate = ctx.Barrier(len(members), timeout=10)
    jobs = [ctx.Process(target=target, args=(room, gate, name)) for name in members]
    for job in jobs:
        job.start()
    try:
        for job in jobs:
            job.join(timeout=15)
            assert job.exitcode == 0
    finally:
        for job in jobs:
            if job.is_alive():
                job.terminate()
                job.join()


def _participate(room, gate, name):
    gate.wait()
    if name != "codex":
        room.join(name)
    gate.wait()
    if name == "codex":
        room.control(name, "go")
    gate.wait()
    room.post(name, "proposal", name)
    gate.wait()
    for i in range(5):
        room.post(name, "progress", f"{name}-{i}")


def test_parallel_join_and_send(room):
    members = ["codex", "claude", "antigravity", "other"]
    _parallel(room, _participate, members)
    with room.transaction() as r:
        assert set(r.members) == set(members)
        assert r.phase == "discuss"
        assert len(r.messages) == len({m["id"] for m in r.messages}) == 24
        progress = {m["content"] for m in r.messages if m["type"] == "progress"}
        assert progress == {f"{name}-{i}" for name in members for i in range(5)}


def _join_or_go(room, gate, name):
    gate.wait()
    if name == "codex":
        room.control(name, "go")
    else:
        try:
            room.join(name)
        except ProtocolError:
            assert room.status()["phase"] == "think"


def test_join_racing_go_freezes_one_consistent_roster(room):
    room.join("claude")
    _parallel(room, _join_or_go, ["codex", "antigravity"])
    state = room.status()
    assert state["phase"] == "think"
    assert state["members"] in (["codex", "claude"], ["codex", "claude", "antigravity"])
    assert (room.path / "workspace/antigravity").exists() == ("antigravity" in state["members"])
    with pytest.raises(ProtocolError):
        room.join("late")


def test_countdown_restarts_only_for_new_member(room, monkeypatch):
    now = 100
    monkeypatch.setattr("agentic_team.room.time.time", lambda: now)
    assert room.status()["starts_at"] is None
    room.join("claude")
    assert room.status()["starts_at"] == 160
    now = 159
    room.join("antigravity")
    now = 218
    with pytest.raises(ProtocolError):
        room.join("claude")
    assert room.status()["starts_at"] == 219
    now = 219
    assert room.status()["phase"] == "think"


def test_visibility_and_resume(room):
    room.join("claude")
    room.join("antigravity")
    room.control("codex", "go")
    proposal = room.post("codex", "proposal", "first")
    room.control("codex", "stop")
    with room.transaction() as r:
        assert r.phase == "stopped" and not r.visible("claude")
    with pytest.raises(ProtocolError):
        room.post("claude", "proposal", "too early")
    with pytest.raises(ProtocolError):
        room.control("antigravity", "resume")
    room.control("codex", "resume")
    room.post("claude", "proposal", "second")
    room.post("antigravity", "proposal", "third")
    q = room.post("claude", "question", "size?", to="antigravity")
    with pytest.raises(ProtocolError):
        room.post("antigravity", "reply", "bad", to="claude", reply_to=proposal["id"])
    reply = room.post("antigravity", "reply", "ten", to="claude", reply_to=q["id"])
    with pytest.raises(ProtocolError):
        room.post("antigravity", "reply", "again", to="claude", reply_to=q["id"])
    with room.transaction() as r:
        assert r.visible("claude")[-2:] == r.visible("antigravity")[-2:] == [q, reply]
        assert len(r.visible("codex")) == 3


def _debate(room, names):
    for name in names[1:]:
        room.join(name)
    room.control("codex", "go")
    proposals = [room.post(n, "proposal", f"{n} plan") for n in names]
    for i, name in enumerate(names):
        room.post(name, "discussion", "reviewed", reply_to=proposals[i - 1]["id"])


def _draft(room, revision):
    tasks = {n: f"task for {n}" for n in room.status()["members"]}
    return room.post("codex", "assignment", "Use FIFO", revision=revision, assignments=tasks)


def test_missing_duplicate_and_stale_votes_do_not_create_majority(room):
    _debate(room, ["codex", "claude"])
    first = _draft(room, 1)
    room.post("codex", "vote", "ok", choice="yes", revision=1)
    with pytest.raises(ProtocolError):
        room.post("codex", "vote", "twice", choice="yes", revision=1)
    room.post("codex", "close", "timeout", revision=1)
    _draft(room, 2)
    for revision in (1, 2):
        with pytest.raises(ProtocolError):
            room.post(
                "claude", "vote", "stale", choice="yes", revision=revision, reply_to=first["id"]
            )
    room.post("codex", "vote", "ok", choice="yes", revision=2)
    room.post("claude", "vote", "unsafe", choice="no", revision=2)
    status = room.status()
    assert status["phase"] == "blocked"
    assert status["ballots"][0]["votes"] == {"codex": "yes"}
    assert not any(b["approved"] for b in status["ballots"])
    with pytest.raises(ProtocolError):
        _draft(room, 3)


def test_manual_majority_peer_review_and_report(room):
    names = ["codex", "claude", "antigravity"]
    _debate(room, names)
    _draft(room, 1)
    room.post("codex", "vote", "ok", choice="yes", revision=1)
    room.post("claude", "vote", "ok", choice="yes", revision=1)
    room.post("antigravity", "vote", "Starvation risk", choice="no", revision=1)
    decision = json.loads((room.path / "decisions/v1.json").read_text())
    assert decision["approved"] and decision["majority"] == 2
    results = [room.post(n, "result", f"work by {n}") for n in names]
    for i, name in enumerate(names):
        room.post(name, "review", "verified", reply_to=results[i - 1]["id"])
    with pytest.raises(ProtocolError):
        room.post("codex", "final", "no evidence")
    room.post("codex", "final", "Implemented", evidence="queue test passed")
    assert room.status()["phase"] == "complete"
    report = (room.path / "result.md").read_text()
    for text in (
        "Design a queue",
        "Use FIFO",
        "Starvation risk",
        "Implemented",
        "queue test passed",
    ):
        assert text in report
    for name in names:
        path = f"workspace/{name}/result.md"
        assert path in report and (room.path / path).read_text().strip() == f"work by {name}"


def test_rooms_are_separate_and_locally_excluded(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    exclude = tmp_path / ".git/info/exclude"
    original = exclude.read_bytes()
    exclude.chmod(0o444)
    first = Room.create(tmp_path, "codex", "one")
    second = Room.create(tmp_path, "codex", "two")
    first.join("claude")
    assert first.path != second.path and second.task() == "two"
    assert second.status()["members"] == ["codex"]
    assert exclude.read_bytes() == original
    assert (tmp_path / ".agentic-team/.gitignore").read_text() == "*\n"
    assert not (tmp_path / ".gitignore").exists()
    subprocess.run(
        ["git", "check-ignore", "-q", ".agentic-team/AT-001/task.md"], cwd=tmp_path, check=True
    )


def test_unsafe_member_and_symlink_rejected(room, tmp_path):
    for name in ("../escape", "all", "codex"):
        with pytest.raises(ProtocolError):
            room.join(name)
    target = tmp_path / "outside"
    target.mkdir()
    (room.path / "workspace/claude").symlink_to(target)
    with pytest.raises(ProtocolError):
        room.join("claude")
    assert room.status()["members"] == ["codex"]
    assert not list(target.iterdir())


def test_status_uses_read_lock_and_no_writes_at_countdown(room, monkeypatch):
    import os

    room.join("claude")
    meta = room.path / "room.json"
    before = meta.read_bytes()
    now = json.loads(before)["last_join"] + 60
    monkeypatch.setattr("agentic_team.room.time.time", lambda: now)
    real_open = os.open

    def readonly(path, flags, *args, **kwargs):
        assert not flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT)
        return real_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", readonly)
    assert room.status()["phase"] == "think"
    assert meta.read_bytes() == before


@pytest.mark.parametrize(
    "change",
    [
        {"from": "outsider"},
        {"from": "codex"},
        {"revision": 2},
        {"reply_to": "msg-000001"},
        {"choice": "maybe"},
        {"type": "final", "evidence": "not reviewed"},
    ],
)
def test_persisted_ballots_must_still_follow_protocol(room, change):
    _debate(room, ["codex", "claude"])
    _draft(room, 1)
    room.post("codex", "vote", "yes", revision=1, choice="yes")
    vote = room.post("claude", "vote", "yes", revision=1, choice="yes")
    path = room.path / "messages" / (vote["id"] + ".json")
    path.write_text(json.dumps({**vote, **change}))
    with pytest.raises(ProtocolError, match=vote["id"]):
        room.status()
    with pytest.raises(ProtocolError):
        room.post("codex", "result", "unapproved")
    assert not (room.workspace("codex") / "result.md").exists()


@pytest.fixture
def approved(room):
    _debate(room, ["codex", "claude"])
    _draft(room, 1)
    for member in ("codex", "claude"):
        room.post(member, "vote", "OK", revision=1, choice="yes")
    return room


def test_existing_result_cannot_misrepresent_a_delivery(approved):
    path = approved.workspace("claude") / "result.md"
    path.write_text("Earlier, unrelated work")
    before = approved.status()
    with pytest.raises(ProtocolError, match="result.md"):
        approved.post("claude", "result", "New work")
    assert path.read_text() == "Earlier, unrelated work"
    assert approved.status() == before
    path.rename(path.with_suffix(".bak"))
    approved.post("claude", "result", "New work")
    assert path.read_text().strip() == "New work"


def test_final_report_recovered_after_interrupted_write(approved, monkeypatch):
    import agentic_team.room as storage

    room = approved
    first, second = [room.post(n, "result", "work") for n in ("codex", "claude")]
    room.post("codex", "review", "OK", reply_to=second["id"])
    room.post("claude", "review", "OK", reply_to=first["id"])
    report = room.path / "result.md"
    original = storage.save

    def interrupted(path, data):
        if path == report:
            raise OSError("disk full")
        original(path, data)

    with monkeypatch.context() as patch:
        patch.setattr(storage, "save", interrupted)
        with pytest.raises(OSError, match="disk full"):
            room.post("codex", "final", "Delivered", evidence="verified")
    room = Room(room.project, room.path.name)
    status = room.status()
    assert status["phase"] == "recovery" and not report.exists()
    assert status["actions"]["codex"] == "resume"
    room.control("codex", "resume")
    assert room.status()["phase"] == "complete"
    assert room.status()["message_count"] == status["message_count"]
    assert "verified" in report.read_text()
    report.unlink()
    assert room.status()["phase"] == "recovery"
    room.control("codex", "resume")
    assert "Delivered" in report.read_text()


def test_malformed_state_gives_a_room_error(room):
    path = room.path / "room.json"
    state = json.loads(path.read_text())
    state.pop("coordinator")
    path.write_text(json.dumps(state))
    with pytest.raises(ProtocolError, match="room.json"):
        room.status()


def test_rebuild_missing_contribution_and_decision_without_voting_again(approved):
    room = approved
    first, second = [room.post(n, "result", n) for n in ("codex", "claude")]
    room.post("codex", "review", "OK", reply_to=second["id"])
    room.post("claude", "review", "OK", reply_to=first["id"])
    room.post("codex", "final", "Delivered", evidence="verified")
    original = room.status()
    for path in (room.path / "decisions/v1.json", room.path / "workspace/claude/result.md"):
        contents = path.read_bytes()
        path.unlink()
        assert room.status()["phase"] == "recovery"
        room.control("codex", "resume")
        assert path.read_bytes() == contents
        assert room.status() == original


def test_skip_missing_delivery_keeps_threshold_and_allows_completion(room):
    _debate(room, ["codex", "claude", "antigravity"])
    _draft(room, 1)
    for name in ("codex", "claude"):
        room.post(name, "vote", "ok", choice="yes", revision=1)
    room.post("codex", "close", "timeout", revision=1)
    first = room.post("codex", "result", "A")
    second = room.post("claude", "result", "B")
    room.post("claude", "question", "ready?", to="antigravity")
    with pytest.raises(ProtocolError):
        room.post("claude", "skip", "unavailable", member="antigravity")
    with pytest.raises(ProtocolError):
        room.post("codex", "skip", "", member="antigravity")
    room.post("codex", "skip", "quota exhausted", member="antigravity")
    with pytest.raises(ProtocolError):
        room.post("codex", "skip", "absent", member="claude")
    with pytest.raises(ProtocolError):
        room.post("antigravity", "result", "late")
    assert room.status()["ballots"][0]["majority"] == 2
    assert room.status()["active"] == ["codex", "claude"]
    room.post("codex", "review", "ok", reply_to=second["id"])
    room.post("claude", "review", "ok", reply_to=first["id"])
    room.post("codex", "final", "done", evidence="checked both")
    assert room.status()["phase"] == "complete"
    text = (room.path / "result.md").read_text()
    assert "antigravity (no delivery)" in text and "quota exhausted" in text
    assert "workspace/antigravity/result.md" not in text


def test_skip_before_debate_does_not_reduce_majority(room):
    for member in ("a", "b", "c"):
        room.join(member)
    room.control("codex", "go")
    room.post("codex", "skip", "unreachable", member="a")
    names = ["codex", "b", "c"]
    proposals = [room.post(n, "proposal", "plan") for n in names]
    for i, name in enumerate(names):
        room.post(name, "discussion", "ok", reply_to=proposals[i - 1]["id"])
    room.post("codex", "assignment", "plan", revision=1, assignments={n: "task" for n in names})
    for name in names:
        room.post(name, "vote", "reason", revision=1, choice="no" if name == "b" else "yes")
    ballot = room.status()["ballots"][0]
    assert ballot["majority"] == 3 and ballot["closed"] and not ballot["approved"]


def test_skipping_reviewer_keeps_delivery_and_reassigns_outstanding_review(room):
    names = ["codex", "a", "b"]
    _debate(room, names)
    _draft(room, 1)
    for n in names:
        room.post(n, "vote", "ok", choice="yes", revision=1)
    host, a, b = [room.post(n, "result", "work") for n in names]
    room.post("codex", "review", "ok", reply_to=b["id"])
    room.post("codex", "skip", "offline", member="a")
    room.post("b", "review", "ok", reply_to=host["id"])
    with pytest.raises(ProtocolError):
        room.post("codex", "final", "early", evidence="not ready")
    room.post("b", "review", "ok", reply_to=a["id"])
    room.post("codex", "final", "done", evidence="all reviewed")
    assert "workspace/a/result.md" in (room.path / "result.md").read_text()


def test_edited_delivery_does_not_lock_room(approved):
    room = approved
    a, b = [room.post(n, "result", "accepted") for n in ("codex", "claude")]
    changed = room.workspace("claude") / "result.md"
    changed.write_text("manual change")
    room.post("codex", "review", "ok", reply_to=b["id"])
    room.control("codex", "stop")
    room.control("codex", "resume")
    room.post("claude", "review", "ok", reply_to=a["id"])
    room.post("codex", "final", "done", evidence="checked")
    assert changed.read_text() == "manual change"
    assert f"messages/{b['id']}.json" in (room.path / "result.md").read_text()


def test_configurable_mixed_room_join_window(tmp_path, monkeypatch):
    now = 0
    monkeypatch.setattr("agentic_team.room.time.time", lambda: now)
    room = Room.create(tmp_path, "codex", "task", ["claude"], join_timeout=180)
    now = 61
    room.join("antigravity")
    assert room.status()["starts_at"] == 241
    now = 241
    with pytest.raises(ProtocolError, match="Already a member"):
        room.join("antigravity")
    with pytest.raises(ProtocolError, match="frozen"):
        room.join("other")


def test_recover_active_room_without_repeating_delivery(approved):
    approved.post("codex", "result", "accepted")
    original = approved.status()
    assert original["phase"] == "execute"
    outputs = [approved.path / "decisions/v1.json", approved.workspace("codex") / "result.md"]
    contents = [path.read_bytes() for path in outputs]
    for path in outputs:
        path.unlink()
    assert approved.status()["phase"] == "recovery"
    assert all(not path.exists() for path in outputs)
    approved.control("codex", "resume")
    assert [path.read_bytes() for path in outputs] == contents
    assert approved.status() == original


def test_recover_blocked_room_decision(room):
    _debate(room, ["codex", "claude"])
    for revision in (1, 2):
        _draft(room, revision)
        room.post("codex", "close", "no votes", revision=revision)
    decision = room.path / "decisions/v2.json"
    original = decision.read_bytes()
    decision.unlink()
    assert room.status()["phase"] == "recovery"
    room.control("codex", "resume")
    assert room.status()["phase"] == "blocked"
    assert decision.read_bytes() == original


@pytest.mark.parametrize("kind", ["directory", "symlink", "dangling"])
def test_replaced_delivery_does_not_block_the_room(approved, tmp_path, kind):
    accepted = approved.post("codex", "result", "accepted")
    output = approved.workspace("codex") / "result.md"
    output.unlink()
    target = tmp_path / "unrelated"
    if kind == "directory":
        output.mkdir()
    else:
        output.symlink_to(target)
    if kind == "symlink":
        # Matching content must not turn a link into the recorded delivery.
        target.write_text("accepted\n")

    assert approved.status()["phase"] == "execute"
    peers = [name for name in approved.status()["members"] if name != "codex"]
    for name in peers:
        approved.post(name, "result", "work")
    while approved.status()["phase"] == "review":
        turns = {name: wait(approved, name, 0) for name in ("codex", *peers)}
        reviews = [(name, t) for name, t in turns.items() if t["action"] == "review"]
        if not reviews:
            break
        for name, turn in reviews[:1]:
            approved.post(name, "review", "ok", reply_to=turn["reply_to"])
    approved.post("codex", "final", "done", evidence="none")

    assert approved.status()["phase"] == "complete"
    assert output.is_dir() if kind == "directory" else output.is_symlink()
    assert target.exists() == (kind == "symlink")
    report = (approved.path / "result.md").read_text()
    assert f"messages/{accepted['id']}.json" in report
    assert "workspace/codex/result.md" not in report


@pytest.mark.parametrize("change", [{"timestamp": None}, {"timestamp": {}}, {"version": True}])
def test_replay_rejects_invalid_message_metadata(room, change):
    room.join("peer")
    room.control("codex", "go")
    msg = room.post("codex", "proposal", "test")
    path = room.path / "messages" / (msg["id"] + ".json")
    path.write_text(json.dumps({**msg, **change}))
    with pytest.raises(ProtocolError, match="Invalid room message"):
        room.status()


@pytest.mark.parametrize(
    "field, value", [("last_join", float("inf")), ("version", True), ("epoch", -1)]
)
def test_invalid_room_fields_do_not_escape_as_json(room, field, value):
    meta = room.path / "room.json"
    meta.write_text(json.dumps({**json.loads(meta.read_text()), field: value}))
    with pytest.raises(ProtocolError, match="room.json"):
        room.status()


def test_blocked_room_cannot_be_stopped_or_reclaimed(tmp_path, monkeypatch):
    room = Room.create(tmp_path, "codex", "task", ["claude"])
    room.control("codex", "go")
    room.post("codex", "proposal", "A")
    monkeypatch.setattr(adapters, "invoke", lambda *_, **__: "B")
    run_one(room, "codex")
    room.post("codex", "discussion", "ok", reply_to="msg-000002")
    run_one(room, "codex")
    room.post("codex", "assignment", "v1", revision=1, assignments={"codex": "a", "claude": "b"})
    room.post("codex", "close", "no votes", revision=1)
    room.post("codex", "assignment", "v2", revision=2, assignments={"codex": "a", "claude": "b"})

    def fail(*_, **__):
        raise adapters.AdapterError("offline")

    monkeypatch.setattr(adapters, "invoke", fail)
    run_one(room, "codex")
    room.post("codex", "close", "no votes", revision=2)
    assert room.status()["phase"] == "blocked"
    with pytest.raises(ProtocolError, match="blocked"):
        room.control("codex", "stop")
    with pytest.raises(ProtocolError, match="Already a member"):
        room.join("claude")

    meta = room.path / "room.json"
    meta.write_text(json.dumps({**json.loads(meta.read_text()), "paused": True}))
    assert room.status()["phase"] == "blocked"
    with pytest.raises(ProtocolError, match="Already a member"):
        room.join("claude")

    decision = room.path / "decisions/v2.json"
    original = decision.read_bytes()
    decision.unlink()
    assert room.status()["phase"] == "recovery"
    room.control("codex", "resume")
    assert room.status()["phase"] == "blocked"
    assert decision.read_bytes() == original
