"""POSIX room store. One short lock per mutation. No lock held during inference."""

import fcntl
import json
import os
import re
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from .protocol import Round, body, member_id, require

JOIN_DELAY = 60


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


def ignore_rooms(project):
    """Use Git's local exclude, including in linked worktrees."""
    try:
        git = subprocess.run(
            ["git", "rev-parse", "--path-format=absolute", "--git-path", "info/exclude"],
            cwd=project,
            text=True,
            capture_output=True,
            check=False,
        )
    except FileNotFoundError:
        return
    if git.returncode:
        return
    exclude = safe(Path(git.stdout.strip()))
    exclude.parent.mkdir(exist_ok=True)
    with exclude.open("a+", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        if ".agentic-team/" not in f.read().splitlines():
            f.write("\n.agentic-team/\n")
            f.flush()


class Room:
    def __init__(self, project: Path, room_id: str):
        self.project = project.resolve(strict=True)
        require(re.fullmatch(r"AT-[0-9]{3,}", room_id), "Expected a room ID such as AT-001")
        self.path = safe(safe(self.project / ".agentic-team") / room_id)
        require(self.path.is_dir(), f"Room {room_id} not found in {self.project}")

    @classmethod
    def create(cls, project, host, task, auto=()):
        member_id(host)
        task = body(task)
        members = [host, *map(member_id, auto)]
        require(len(set(members)) == len(members), "Duplicate member or coordinator")
        project = project.resolve(strict=True)
        ignore_rooms(project)
        root = directory(project / ".agentic-team")
        with locked(root / ".create.lock"):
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
                    "started": False,
                    "paused": False,
                    "phase": "join",
                    "failures": {},
                    "epoch": 0,
                    "last_join": time.time(),
                },
            )
        return room

    def workspace(self, name):
        return directory(safe(self.path / "workspace") / member_id(name))

    def load_round(self, state):
        messages = []
        for p in sorted(safe(self.path / "messages").glob("msg-*.json")):
            m = json.loads(safe(p).read_text(encoding="utf-8"))
            require(
                m["id"] == p.stem == f"msg-{len(messages) + 1:06d}"
                and m["room"] == state["room"]
                and m["version"] == 1,
                "Corrupt or missing room message",
            )
            messages.append(m)
        require(len(messages) >= state.get("message_count", 0), "Missing published message")
        return Round(state, messages)

    @contextmanager
    def transaction(self, *, read_only=False):
        safe(self.path.parent)
        safe(self.path)
        meta = self.path / "room.json"
        with locked(self.path / ".lock", shared=read_only):
            original = safe(meta).read_text(encoding="utf-8")
            state = json.loads(original)
            require(state["version"] == 1 and state["room"] == self.path.name, "Invalid room")
            if (
                not state["paused"]
                and not state["started"]
                and len(state["members"]) >= 2
                and time.time() >= state["last_join"] + JOIN_DELAY
            ):
                state["started"] = True
            current = self.load_round(state)
            yield current
            if read_only:
                return
            latest = Round(state, current.messages)
            state["phase"] = latest.phase
            state["message_count"] = len(current.messages)
            if state != json.loads(original):
                self.project_files(latest)
                save(meta, state)

    def project_files(self, r):
        """Rebuild human-readable files after a message or a recovered partial write."""
        for draft, tally in zip(r.drafts, r.tallies):
            save(
                safe(self.path / "decisions") / f"v{tally['revision']}.json",
                dict(draft=draft, **tally),
            )
        for name, message in r.submitted("result").items():
            output = self.workspace(name) / "result.md"
            if not safe(output).exists():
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
            lines += ["## Contributions"] + [f"- [{n}](workspace/{n}/result.md)" for n in r.members]
            lines += ["## Outcome", final["content"], "## Verification", final["evidence"]]
            save(self.path / "result.md", "\n\n".join(lines) + "\n")

    def task(self):
        return safe(self.path / "task.md").read_text(encoding="utf-8").strip()

    def join(self, name):
        member_id(name)
        with self.transaction() as r:
            # A failed automatic seat can be resumed by that same client in its
            # open conversation without adding a member or changing the quorum.
            if name in r.state["failures"] and r.phase not in ("stopped", "blocked", "complete"):
                r.state["auto"].remove(name)
                del r.state["failures"][name]
                return
            require(r.phase == "join", "Roster frozen or room stopped")
            require(name not in r.members, "Already a member; use wait or resume")
            self.workspace(name)
            r.members.append(name)
            r.state["last_join"] = time.time()

    def control(self, name, command):
        with self.transaction() as r:
            require(name == r.host, "Only the coordinator can control this room")
            require(r.phase != "complete", "Room already complete")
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

    def post(self, name, kind, content, **fields):
        with self.transaction() as r:
            self.human(r, name)
            return self.publish(r, name, kind, content, **fields)

    def publish(self, r, name, kind, content, **fields):
        if kind == "vote" and r.drafts and fields.get("reply_to") is None:
            fields["reply_to"] = r.drafts[-1]["id"]
        msg = r.message(name, kind, content, **fields)
        msg["timestamp"] = time.time()
        save(safe(self.path / "messages") / (msg["id"] + ".json"), msg)
        r.messages.append(msg)
        return msg

    def status(self):
        with self.transaction(read_only=True) as r:
            return {
                **r.state,
                "phase": r.phase,
                "path": str(self.path),
                "ballots": r.tallies,
                "message_count": len(r.messages),
                "starts_at": r.state["last_join"] + JOIN_DELAY
                if r.phase == "join" and len(r.members) > 1
                else None,
                "actions": {n: r.turn(n).action for n in r.members},
            }
