"""Pure rules for a room. Derive progress from published messages, never model prose."""

import re
from dataclasses import dataclass, field
from typing import Any


class ProtocolError(ValueError):
    pass


def require(ok, message):
    if not ok:
        raise ProtocolError(message)


def member_id(name):
    require(name != "all" and re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", name), "Invalid member ID")
    return name


def body(text):
    text = text.strip()
    require(text and len(text) <= 64000, "Expected 1–64000 characters")
    return text


@dataclass
class Turn:
    action: str
    to: str = "all"
    reply_to: str | None = None
    revision: int | None = None
    context: dict[str, Any] = field(default_factory=dict)


class Round:
    def __init__(self, state, messages):
        self.state = state
        self.members = state["members"]
        self.host = state["coordinator"]
        self.messages = messages
        answered = {m["reply_to"] for m in messages if m["type"] == "reply"}
        self.questions = {
            m["to"]: m for m in messages if m["type"] == "question" and m["id"] not in answered
        }
        self.drafts = [m for m in messages if m["type"] == "assignment"]
        self.revision = len(self.drafts)
        self.majority = len(self.members) // 2 + 1
        self.tallies = [self.tally(i + 1) for i in range(self.revision)]
        self.approved = next((t["revision"] for t in self.tallies if t["approved"]), None)
        self.phase = self._phase()

    def tally(self, revision):
        events = [m for m in self.messages if m.get("revision") == revision]
        votes = {m["from"]: m["choice"] for m in events if m["type"] == "vote"}
        closed = len(votes) == len(self.members) or any(m["type"] == "close" for m in events)
        return {
            "revision": revision,
            "votes": votes,
            "majority": self.majority,
            "closed": closed,
            "approved": closed and list(votes.values()).count("yes") >= self.majority,
        }

    def submitted(self, *kinds):
        return {m["from"]: m for m in self.messages if m["type"] in kinds}

    def _phase(self):
        if self.submitted("final"):
            return "complete"
        if self.state["paused"]:
            return "stopped"
        if not self.state["started"]:
            return "join"
        if len(self.submitted("proposal")) < len(self.members):
            return "think"
        if len(self.submitted("discussion", "objection")) < len(self.members):
            return "discuss"
        if not self.revision or not self.approved:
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
        if self.phase == "discuss" and name not in self.submitted("discussion", "objection"):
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
                and revision == self.revision,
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
