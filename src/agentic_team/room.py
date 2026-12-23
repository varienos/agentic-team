"""POSIX room store. One short lock per mutation. No lock held during inference."""

import fcntl
import json
import math
import os
import re
import tempfile
import time
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path

from .adapters import YOLO_PROVIDERS
from .protocol import ProtocolError, Round, body, member_id, require

JOIN_DELAY = 60


def valid_time(value):
    return type(value) in (int, float) and math.isfinite(value)


def retire_auto(state, name):
    """A skipped or manually claimed seat can no longer launch a CLI."""
    for field in ("auto", "yolo"):
        if name in state[field]:
            state[field].remove(name)
    state["failures"].pop(name, None)


def safe(path):
    require(not path.is_symlink(), f"Refusing symlink: {path}")
    return path


def directory(path):
    safe(path).mkdir(mode=0o700, exist_ok=True)
    return path


def save(path, data):
    if not isinstance(data, str):
        data = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        staged = Path(tmp.name)
        try:
            tmp.write(data.encode())
            tmp.close()
            staged.replace(safe(path))
        finally:
            staged.unlink(missing_ok=True)


@contextmanager
def locked(path, *, blocking=True, shared=False):
    flags = os.O_RDONLY if shared else os.O_WRONLY | os.O_CREAT
    fd = os.open(path, flags | os.O_NOFOLLOW, 0o600)
    try:
        mode = fcntl.LOCK_SH if shared else fcntl.LOCK_EX
        fcntl.flock(fd, mode | (0 if blocking else fcntl.LOCK_NB))
        yield
    finally:
        os.close(fd)


def ignore_rooms(root):
    """Keep rooms local even if .git itself is read-only in the host sandbox."""
    path = safe(root / ".gitignore")
    previous = path.read_text(encoding="utf-8") if path.exists() else ""
    if previous.splitlines()[-1:] != ["*"]:
        save(path, previous + ("\n" if previous and not previous.endswith("\n") else "") + "*\n")


class Room:
    def __init__(self, project: Path, room_id: str):
        self.project = project.resolve(strict=True)
        require(re.fullmatch(r"AT-[0-9]{3,}", room_id), "Expected a room ID such as AT-001")
        self.path = safe(safe(self.project / ".agentic-team") / room_id)
        require(self.path.is_dir(), f"Room {room_id} not found in {self.project}")

    @classmethod
    def create(cls, project, host, task, auto=(), *, join_timeout=JOIN_DELAY):
        require(
            type(join_timeout) is int and 1 <= join_timeout <= 86400,
            "Join timeout must be 1–86400 seconds",
        )
        member_id(host)
        task = body(task)
        members = [host, *map(member_id, auto)]
        require(len(set(members)) == len(members), "Duplicate member or coordinator")
        project = project.resolve(strict=True)
        root = directory(project / ".agentic-team")
        with locked(root / ".create.lock"):
            ignore_rooms(root)
            serial = (
                max(
                    (
                        int(p.name[3:])
                        for p in root.glob("AT-*")
                        if re.fullmatch(r"AT-[0-9]+", p.name)
                    ),
                    default=0,
                )
                + 1
            )
            room_id = f"AT-{serial:03d}"
            (root / room_id).mkdir(mode=0o700)
            room = cls(project, room_id)
            (room.path / ".lock").touch(mode=0o600, exist_ok=False)
            for folder in ("messages", "decisions", "workspace"):
                directory(room.path / folder)
            for name in members:
                room.workspace(name)
            save(room.path / "task.md", task + "\n")
            save(
                room.path / "room.json",
                {
                    "version": 1,
                    "room": room_id,
                    "coordinator": host,
                    "members": members,
                    "message_count": 0,
                    "auto": list(auto),
                    "yolo": [name for name in auto if name in YOLO_PROVIDERS],
                    "started": False,
                    "paused": False,
                    "phase": "join",
                    "failures": {},
                    "epoch": 0,
                    "join_timeout": join_timeout,
                    "last_join": time.time(),
                },
            )
        return room

    def workspace(self, name):
        return directory(directory(self.path / "workspace") / member_id(name))

    def read_state(self, meta):
        try:
            state = json.loads(safe(meta).read_text(encoding="utf-8"))
            members, auto = state["members"], state["auto"]
            state.setdefault("join_timeout", JOIN_DELAY)
            yolo = state.setdefault("yolo", [])
            require(
                type(state["version"]) is int
                and state["version"] == 1
                and state["room"] == self.path.name
                and isinstance(members, list)
                and members
                and members[0] == state["coordinator"]
                and len({member_id(n) for n in members}) == len(members)
                and isinstance(auto, list)
                and len(set(auto)) == len(auto)
                and set(auto) <= set(members[1:])
                and isinstance(yolo, list)
                and len(set(yolo)) == len(yolo)
                and set(yolo) <= set(auto) & YOLO_PROVIDERS
                and isinstance(state["failures"], dict)
                and state["failures"].keys() <= set(auto)
                and valid_time(state["last_join"])
                and type(state["join_timeout"]) is int
                and 1 <= state["join_timeout"] <= 86400
                and type(state["epoch"]) is int
                and state["epoch"] >= 0
                and type(state["message_count"]) is int
                and state["message_count"] >= 0
                and type(state["started"]) is bool
                and type(state["paused"]) is bool
                and (not state["started"] or len(members) >= 2),
                "Invalid roster or room state",
            )
        except (KeyError, ValueError, TypeError, OverflowError, RecursionError) as exc:
            raise ProtocolError("Invalid room.json") from exc
        return state

    def load_round(self, state):
        # Pause is a present-day control, not a prohibition on past events.
        current = Round({**state, "paused": False})
        for p in sorted(safe(self.path / "messages").glob("msg-*.json")):
            try:
                message = json.loads(safe(p).read_text(encoding="utf-8"))
                require(message["id"] == p.stem, "Filename mismatch")
                require(type(message["version"]) is int, "Invalid version")
                require(valid_time(message["timestamp"]), "Invalid message timestamp")
                current.restore(message)
            except (
                KeyError,
                TypeError,
                ValueError,
                AttributeError,
                OverflowError,
                RecursionError,
            ) as exc:
                raise ProtocolError(f"Invalid room message: {p.name}") from exc
        require(len(current.messages) >= state["message_count"], "Missing published message")
        # A skip message can survive a crash before the failure map is saved.
        for skipped in current.skipped:
            retire_auto(state, skipped)
        current.state = state
        return current

    def needs_recovery(self, r):
        # Each published event is authoritative. room.json is checkpointed only
        # after its derived files are ready.
        if len(r.messages) != r.state["message_count"]:
            return True
        outputs = [self.path / "result.md"] if r.phase == "complete" else []
        outputs.extend(self.path / "decisions" / f"v{i}.json" for i in range(1, r.revision + 1))
        # A member may change or replace a delivery after acceptance. Restore only a missing one.
        return any(not safe(path).is_file() for path in outputs) or any(
            not os.path.lexists(self.path / "workspace" / name / "result.md")
            for name in r.submitted("result")
        )

    @contextmanager
    def transaction(self, *, read_only=False):
        safe(self.path.parent)
        safe(self.path)
        meta = self.path / "room.json"
        with locked(self.path / ".lock", shared=read_only):
            state = self.read_state(meta)
            original = deepcopy(state)
            if (
                not state["paused"]
                and not state["started"]
                and len(state["members"]) >= 2
                and time.time() >= state["last_join"] + state["join_timeout"]
            ):
                state["started"] = True
            current = self.load_round(state)
            yield current
            if read_only:
                return
            if state["epoch"] != original["epoch"]:
                # Persist stop independently of missing or conflicting artifacts.
                # Keep the checkpoint count so later recovery can replay any gaps.
                state["phase"] = current.phase
                save(meta, state)
                return
            repair = self.needs_recovery(current)
            state["phase"] = current.phase
            state["message_count"] = len(current.messages)
            if repair or state != original:
                self.project_files(current)
                save(meta, state)

    def delivery_path(self, name, text):
        path = safe(self.workspace(name) / "result.md")
        if path.exists():
            require(
                path.is_file() and path.read_bytes() == (text + "\n").encode(),
                f"Conflicting delivery. Move {path} before retrying.",
            )
        return path

    def project_files(self, r):
        """Rebuild human-readable files after a message or a recovered partial write."""
        for draft, tally in zip(r.drafts, r.tallies):
            save(
                directory(self.path / "decisions") / f"v{tally['revision']}.json",
                dict(draft=draft, **tally),
            )
        for name, message in r.submitted("result").items():
            output = self.workspace(name) / "result.md"
            if not os.path.lexists(output):
                save(output, message["content"] + "\n")
        if r.phase == "complete":
            final = r.messages[-1]
            lines = [f"# {self.path.name}", self.task(), "## Decision", r.drafts[-1]["content"]]
            for tally in r.tallies:
                lines.append(f"### v{tally['revision']} · {tally['majority']} required")
                lines += [f"- {name}: {tally['votes'].get(name, '—')}" for name in r.members]
            for m in r.messages:
                if m["type"] in ("objection", "review") or m.get("choice") == "no":
                    lines.append(f"**{m['from']} · {m['type']}** {m['content']}")
            if r.skipped:
                lines += ["## Unavailable members"]
                for member, reason in r.skipped.items():
                    missing = (
                        "delivery preserved" if member in r.submitted("result") else "no delivery"
                    )
                    lines.append(f"- {member} ({missing}) · {reason}")
            lines.append("## Contributions")
            for name in r.members:
                if message := r.submitted("result").get(name):
                    path = self.workspace(name) / "result.md"
                    delivery = (message["content"] + "\n").encode()
                    if not path.is_symlink() and path.is_file() and path.read_bytes() == delivery:
                        lines.append(f"- [{name}](workspace/{name}/result.md)")
                    else:
                        lines.append(
                            f"- [{name}](messages/{message['id']}.json) · accepted message (local file changed)"
                        )
            lines += ["## Outcome", final["content"], "## Verification", final["evidence"]]
            save(self.path / "result.md", "\n\n".join(lines) + "\n")

    def task(self):
        return safe(self.path / "task.md").read_text(encoding="utf-8").strip()

    def join(self, name):
        member_id(name)
        with self.transaction() as r:
            # A failed automatic seat, or any automatic seat while paused, can
            # be claimed by that same client without changing the quorum.
            if (
                name in r.state["failures"] or (r.state["paused"] and name in r.state["auto"])
            ) and r.phase not in ("blocked", "complete"):
                retire_auto(r.state, name)
                return
            require(name not in r.members, "Already a member; use wait or resume")
            require(r.phase == "join", "Roster frozen or room stopped")
            self.workspace(name)
            r.members.append(name)
            r.state["last_join"] = time.time()

    def control(self, name, command):
        with self.transaction() as r:
            require(name == r.host, "Only the coordinator can control this room")
            if r.phase in ("complete", "blocked"):
                require(command == "resume" and self.needs_recovery(r), f"Room already {r.phase}")
                return
            if command == "go":
                require(
                    r.phase == "join" and len(r.members) >= 2, "Need an open room with 2+ members"
                )
                r.state["started"] = True
            elif command == "stop":
                r.state["paused"] = True
                r.state["epoch"] += 1
            elif command == "resume":
                if r.state["paused"] and not r.state["started"]:
                    r.state["last_join"] = time.time()
                r.state["paused"] = False
                r.state["failures"].clear()
            else:
                raise ValueError("Invalid control command")

    @staticmethod
    def human(r, name):
        require(name in r.members and name not in r.state["auto"], "Expected a manual member")

    def post(self, name, kind, content, *, epoch=None, **fields):
        with self.transaction() as r:
            self.human(r, name)
            require(
                epoch is None or epoch == r.state["epoch"],
                "Stale turn. Run wait again and pass its current --epoch value.",
            )
            return self.publish(r, name, kind, content, **fields)

    def publish(self, r, name, kind, content, **fields):
        if kind == "vote" and r.drafts and fields.get("reply_to") is None:
            fields["reply_to"] = r.drafts[-1]["id"]
        msg = r.message(name, kind, content, **fields)
        if kind == "result":
            self.delivery_path(name, msg["content"])
        msg["timestamp"] = time.time()
        save(safe(self.path / "messages") / (msg["id"] + ".json"), msg)
        r.record(msg)
        if kind == "skip":
            retire_auto(r.state, msg["member"])
        return msg

    def status(self):
        with self.transaction(read_only=True) as r:
            repair = self.needs_recovery(r)
            return {
                **r.state,
                "phase": "recovery" if repair else r.phase,
                "path": str(self.path),
                "ballots": r.tallies,
                "active": r.active,
                "skipped": r.skipped,
                "message_count": len(r.messages),
                "starts_at": r.state["last_join"] + r.state["join_timeout"]
                if r.phase == "join" and len(r.members) > 1
                else None,
                "actions": {r.host: "resume"}
                if repair
                else {n: r.turn(n).action for n in r.members},
            }
