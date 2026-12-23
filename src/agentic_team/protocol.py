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
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        raise ProtocolError("Invalid UTF-8 text") from None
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
        self.skipped = {}
        self.reviewed = set()
        self.drafts = []
        self.tallies = []
        self._submitted = {}

    @property
    def revision(self):
        return len(self.drafts)

    @property
    def active(self):
        return [name for name in self.members if name not in self.skipped]

    def restore(self, message):
        """Replay a stored event through the same checks as a live turn."""
        fields = {
            key: message[key]
            for key in ("to", "reply_to", "revision", "assignments", "choice", "evidence", "member")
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
            self.questions[message["id"]] = message
        elif kind == "reply":
            del self.questions[message["reply_to"]]
        elif kind == "review":
            self.reviewed.add(message["reply_to"])
        elif kind == "skip":
            member = message["member"]
            self.skipped[member] = message["content"]
            self.questions = {
                key: q for key, q in self.questions.items() if member not in (q["from"], q["to"])
            }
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
        if kind in ("vote", "close", "skip") and self.tallies and not self.tallies[-1]["closed"]:
            ballot = self.tallies[-1]
            votes = ballot["votes"]
            if kind == "vote":
                votes[sender] = message["choice"]
            if kind == "close" or all(n in votes for n in self.active):
                ballot["closed"] = True
                ballot["approved"] = list(votes.values()).count("yes") >= ballot["majority"]

    def submitted(self, kind):
        return self._submitted.get(kind, {})

    @property
    def blocked(self):
        return bool(
            self.revision == 2 and self.tallies[-1]["closed"] and not self.tallies[-1]["approved"]
        )

    @property
    def phase(self):
        if self.submitted("final"):
            return "complete"
        if self.blocked:
            return "blocked"
        if self.state["paused"]:
            return "stopped"
        if not self.state["started"]:
            return "join"
        if not all(n in self.submitted("proposal") for n in self.active):
            return "think"
        if any(
            n not in self.submitted("discussion") and n not in self.submitted("objection")
            for n in self.active
        ):
            return "discuss"
        if not self.revision or not self.tallies[-1]["approved"]:
            return "decide"
        if not all(n in self.submitted("result") for n in self.active):
            return "execute"
        return "review"

    def pending_reviews(self):
        # Keep every actual delivery, including one from a member who left later.
        # Route only unfinished reviews to the next available peer in roster order.
        for sender, result in self.submitted("result").items():
            if result["id"] in self.reviewed:
                continue
            index = self.members.index(sender)
            peers = self.members[index + 1 :] + self.members[:index]
            yield next(peer for peer in peers if peer not in self.skipped), result["id"]

    def turn(self, name):
        require(name in self.members, "Join the room first")
        if name in self.skipped:
            return Turn("skipped")
        if self.phase in ("stopped", "complete", "blocked"):
            return Turn(self.phase)
        if self.phase == "join":
            return Turn("wait")
        if question := next((q for q in self.questions.values() if q["to"] == name), None):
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
            active = self.active
            peer = self.submitted("proposal")[active[active.index(name) - 1]]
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
            pending = list(self.pending_reviews())
            for reviewer, message_id in pending:
                if name == reviewer:
                    return Turn("review", reply_to=message_id)
            if name == self.host and not pending and not self.questions:
                return Turn("finish")
        return Turn("wait")

    def visible(self, name):
        blind = any(n not in self.submitted("proposal") for n in self.active)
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
        member=None,
    ):
        if revision is not None:
            require(type(revision) is int, "Invalid revision")
        turn = self.turn(name)
        require(self.phase not in ("join", "blocked", "stopped", "complete"), "Room is not active")
        require(name not in self.skipped, "Member has been skipped")
        require(to == "all" or to in self.active, "Unknown or inactive recipient")
        require(to != name, "Cannot send a message to yourself")
        extra = {}
        if kind == "skip":
            require(
                name == self.host and to == "all" and reply_to is None,
                "Only the coordinator may skip a member",
            )
            require(member in self.active and member != self.host, "Expected an active peer")
            require(
                len(self.active) - 1 >= len(self.members) // 2 + 1,
                "Cannot skip below the original majority",
            )
            extra["member"] = member
        elif kind in ("question", "progress"):
            require(
                self.phase in ("discuss", "execute"),
                "Questions and progress require discuss or execute",
            )
            if kind == "question":
                require(to != "all", "Address one member")
                require(
                    not any(q["to"] == to and q["from"] == name for q in self.questions.values()),
                    "Wait for the pending reply",
                )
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
            # A question that arrived during generation must not invalidate a
            # discussion or result. The unanswered question is still the member's next turn.
            if turn.action == "reply" and not any(
                q["from"] == name for q in self.questions.values()
            ):
                if (
                    kind in ("discussion", "objection")
                    and self.phase == "discuss"
                    and name not in self.submitted("discussion")
                    and name not in self.submitted("objection")
                ):
                    active = self.active
                    peer = self.submitted("proposal")[active[active.index(name) - 1]]
                    turn = Turn("discussion", "all", peer["id"])
                elif (
                    kind == "result"
                    and self.phase == "execute"
                    and name not in self.submitted("result")
                ):
                    turn = Turn("result")
            require(expected == turn.action and expected != "wait", f"Expected {turn.action}")
            require(to == turn.to, f"Expected recipient {turn.to}")
            require(reply_to == turn.reply_to, f"Expected reply to {turn.reply_to}")
            if kind in ("assignment", "vote"):
                require(revision == turn.revision, f"Expected revision {turn.revision}")
                extra["revision"] = revision
            if kind == "assignment":
                require(
                    assignments and set(assignments) == set(self.active),
                    "Assign one task to each active member",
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
