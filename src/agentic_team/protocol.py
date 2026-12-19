"""Pure rules for a room. Derive progress from published messages, never model prose."""

import re
from dataclasses import dataclass, field
from typing import Any

MAX_TEXT = 64_000


class ProtocolError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise ProtocolError(message)


def member_id(name):
    require(name != "all" and re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", name), "Invalid member ID")
    return name


def body(text):
    # A heredoc normally includes one final newline. Validate before stripping
    # whitespace so an overlong prefix cannot masquerade as a complete input.
    require(
        len(text.removesuffix("\n")) <= MAX_TEXT and text.strip(),
        f"Expected 1–{MAX_TEXT} characters",
    )
    return text.strip()


@dataclass
class Turn:
    action: str
    to: str = "all"
    reply_to: str | None = None
    revision: int | None = None
    context: dict[str, Any] = field(default_factory=dict)


class Round:
    def __init__(self, state):
        self.state = state
        self.members = state["members"]
        self.host = state["coordinator"]
        self.messages = []
        self.questions = {}
        self.drafts = []
        self.tallies = []
        self._submitted = {}

    @property
    def revision(self):
        return len(self.drafts)

    def restore(self, message):
        """Replay a stored event through the same checks as a live turn."""
        fields = {
            key: message[key]
            for key in ("to", "reply_to", "revision", "assignments", "choice", "evidence")
            if key in message
        }
        expected = self.message(message["from"], message["type"], message["content"], **fields)
        require(
            expected == {k: v for k, v in message.items() if k != "timestamp"},
            "Message differs from its validated form",
        )
        self.record(message)

    def record(self, message):
        """Index one validated event. A long discussion needs only one pass."""
        kind, sender = message["type"], message["from"]
        self.messages.append(message)
        self._submitted.setdefault(kind, {})[sender] = message
        if kind == "question":
            self.questions[message["to"]] = message
        elif kind == "reply":
            del self.questions[sender]
        elif kind == "assignment":
            self.drafts.append(message)
            self.tallies.append(
                {
                    "revision": self.revision,
                    "votes": {},
                    "majority": len(self.members) // 2 + 1,
                    "closed": False,
                    "approved": False,
                }
            )
        elif kind in ("vote", "close"):
            ballot = self.tallies[-1]
            votes = ballot["votes"]
            if kind == "vote":
                votes[sender] = message["choice"]
            if kind == "close" or len(votes) == len(self.members):
                ballot["closed"] = True
                ballot["approved"] = list(votes.values()).count("yes") >= ballot["majority"]

    def submitted(self, kind):
        return self._submitted.get(kind, {})

    @property
    def phase(self):
        if self.submitted("final"):
            return "complete"
        if self.state["paused"]:
            return "stopped"
        if not self.state["started"]:
            return "join"
        if len(self.submitted("proposal")) < len(self.members):
            return "think"
        if len(self.submitted("discussion")) + len(self.submitted("objection")) < len(self.members):
            return "discuss"
        if not self.revision or not self.tallies[-1]["approved"]:
            if self.revision and self.tallies[-1]["closed"] and self.revision == 2:
                return "blocked"
            return "decide"
        if len(self.submitted("result")) < len(self.members):
            return "execute"
        return "review"

    def peer(self, name, kind):
        previous = self.members[self.members.index(name) - 1]
        return self.submitted(kind)[previous]

    def turn(self, name):
        require(name in self.members, "Join the room first")
        if self.phase in ("stopped", "complete", "blocked"):
            return Turn(self.phase)
        if self.phase == "join":
            return Turn("wait")
        if question := self.questions.get(name):
            return Turn("reply", question["from"], question["id"])
        if any(q["from"] == name for q in self.questions.values()):
            return Turn("wait")
        if self.phase == "think" and name not in self.submitted("proposal"):
            return Turn("proposal")
        if (
            self.phase == "discuss"
            and name not in self.submitted("discussion")
            and name not in self.submitted("objection")
        ):
            peer = self.peer(name, "proposal")
            return Turn("discussion", "all", peer["id"])
        if self.phase == "decide":
            if not self.revision or self.tallies[-1]["closed"]:
                if name == self.host and not self.questions:
                    return Turn("draft", revision=self.revision + 1)
            elif name not in self.tallies[-1]["votes"]:
                return Turn("vote", reply_to=self.drafts[-1]["id"], revision=self.revision)
        if self.phase == "execute" and name not in self.submitted("result"):
            return Turn("result", context={"assignment": self.drafts[-1]["assignments"][name]})
        if self.phase == "review":
            if name not in self.submitted("review"):
                return Turn("review", reply_to=self.peer(name, "result")["id"])
            if name == self.host and len(self.submitted("review")) == len(self.members):
                return Turn("finish")
        return Turn("wait")

    def visible(self, name):
        blind = len(self.submitted("proposal")) < len(self.members)
        return [
            m
            for m in self.messages
            if (m["from"] == name or m["to"] in ("all", name)) and not (blind and m["from"] != name)
        ]

    def message(
        self,
        name,
        kind,
        content,
        *,
        to="all",
        reply_to=None,
        revision=None,
        assignments=None,
        choice=None,
        evidence=None,
    ):
        if revision is not None:
            require(type(revision) is int, "Invalid revision")
        turn = self.turn(name)
        require(self.phase not in ("join", "blocked", "stopped", "complete"), "Room is not active")
        require(to == "all" or to in self.members, "Unknown recipient")
        require(to != name, "Cannot send a message to yourself")
        extra = {}
        if kind in ("question", "progress"):
            require(
                self.phase in ("discuss", "execute"),
                "Questions and progress require discuss or execute",
            )
            if kind == "question":
                require(to != "all", "Address one member")
                require(to not in self.questions, "Wait for the pending reply")
            require(not reply_to, "Use reply for a response")
        elif kind == "close":
            require(
                name == self.host
                and self.phase == "decide"
                and self.revision
                and not self.tallies[-1]["closed"]
                and revision == self.revision
                and to == "all"
                and reply_to is None,
                "Only the coordinator may close the current ballot",
            )
            extra["revision"] = revision
        else:
            require(
                kind
                in (
                    "proposal",
                    "discussion",
                    "objection",
                    "assignment",
                    "vote",
                    "result",
                    "review",
                    "reply",
                    "final",
                ),
                "Invalid message type",
            )
            expected = {"assignment": "draft", "objection": "discussion", "final": "finish"}.get(
                kind, kind
            )
            require(expected == turn.action and expected != "wait", f"Expected {turn.action}")
            require(to == turn.to, f"Expected recipient {turn.to}")
            require(reply_to == turn.reply_to, f"Expected reply to {turn.reply_to}")
            if kind in ("assignment", "vote"):
                require(revision == turn.revision, f"Expected revision {turn.revision}")
                extra["revision"] = revision
            if kind == "assignment":
                require(
                    assignments and set(assignments) == set(self.members),
                    "Assign one task to each member",
                )
                extra["assignments"] = {key: body(value) for key, value in assignments.items()}
            if kind == "vote":
                require(choice in ("yes", "no"), "Vote yes or no")
                extra["choice"] = choice
            if kind == "final":
                extra["evidence"] = body(evidence or "")
        return {
            "version": 1,
            "room": self.state["room"],
            "id": f"msg-{len(self.messages) + 1:06d}",
            "from": name,
            "to": to,
            "type": kind,
            "reply_to": reply_to,
            "content": body(content),
            **extra,
        }
