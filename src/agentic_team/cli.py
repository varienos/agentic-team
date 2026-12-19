"""Command line for humans and skills. JSON on stdout, errors on stderr."""

import argparse
import json
import math
import sys
from pathlib import Path

from . import adapters
from .driver import wait
from .install import install_skills
from .protocol import MAX_TEXT, require
from .room import Room


def parser():
    p = argparse.ArgumentParser(
        prog="agentic-team", description="Project-local agent collaboration"
    )
    p.add_argument("--project", type=Path, default=Path.cwd(), help="Shared project directory")
    commands = p.add_subparsers(required=True, dest="command")
    commands.add_parser(
        "install", help="Install the shared user skill for Codex, Claude and Gemini"
    )

    def sub(cmd, description, *, text=False):
        child = commands.add_parser(cmd, help=description)
        if cmd != "start":
            child.add_argument("room", metavar="AT-NNN")
        if cmd != "status":
            child.add_argument("--as", dest="member", required=True, help="Your member ID")
        if text:
            child.add_argument("content", nargs="?", help="Text, or read stdin if omitted")
        return child

    start = sub("start", "Open a room with a task", text=True)
    start.add_argument("--auto", default="", help="Comma-separated other CLIs to invite")
    sub("join", "Register a manual participant")
    sub("status", "Show members, actions and votes")
    sub("go", "Freeze the roster early")
    sub("stop", "Pause the room")
    sub("resume", "Unpause or retry failed automatic turns")
    inbox = sub("wait", "Wait for your next turn, driving auto members as coordinator")
    inbox.add_argument("--timeout", type=float, default=90, help="Polling seconds (default 90)")
    send = sub("send", "Publish a contribution")
    send.add_argument(
        "kind",
        choices=(
            "proposal",
            "discussion",
            "objection",
            "question",
            "reply",
            "progress",
            "result",
            "review",
        ),
    )
    send.add_argument("content", nargs="?")
    send.add_argument("--to", default="all")
    send.add_argument("--reply-to")
    draft = sub("draft", "Propose a decision and assign each member work")
    draft.add_argument("revision", type=int)
    draft.add_argument("content", nargs="?")
    draft.add_argument(
        "--assign", nargs=2, action="append", required=True, metavar=("MEMBER", "TASK")
    )
    vote = sub("vote", "Vote on a revision and give a reason")
    vote.add_argument("revision", type=int)
    vote.add_argument("choice", choices=("yes", "no"))
    vote.add_argument("content", nargs="?")
    close = sub("close-vote", "Close a ballot with missing votes, keeping the same majority")
    close.add_argument("revision", type=int)
    finish = sub("finish", "Publish the integrated outcome and verification", text=True)
    finish.add_argument("--evidence", required=True, help="Checks run, results and limitations")
    return p


def content(args):
    if args.content is not None:
        return args.content
    require(not sys.stdin.isatty(), "Supply text as an argument or on stdin")
    # Allow one final newline and read one more character to detect overflow.
    return sys.stdin.read(MAX_TEXT + 2)


def dispatch(args):
    cmd = args.command
    if cmd == "install":
        return {"installed": [str(p) for p in install_skills()]}
    if cmd == "start":
        auto = args.auto.split(",") if args.auto else []
        for provider in auto:
            adapters.check_provider(provider)
        return Room.create(args.project, args.member, content(args), auto).status()
    room = Room(args.project, args.room)
    if cmd == "status":
        return room.status()
    name = args.member
    if cmd == "wait":
        require(math.isfinite(args.timeout) and args.timeout >= 0, "Invalid timeout")
        return wait(room, name, args.timeout)
    if cmd == "join":
        room.join(name)
    elif cmd in ("go", "stop", "resume"):
        room.control(name, cmd)
    elif cmd == "send":
        return room.post(name, args.kind, content(args), to=args.to, reply_to=args.reply_to)
    elif cmd == "draft":
        assignments = dict(args.assign)
        require(len(assignments) == len(args.assign), "Duplicate assignment")
        return room.post(
            name, "assignment", content(args), revision=args.revision, assignments=assignments
        )
    elif cmd == "vote":
        return room.post(name, "vote", content(args), revision=args.revision, choice=args.choice)
    elif cmd == "close-vote":
        return room.post(name, "close", "Ballot closed by coordinator", revision=args.revision)
    elif cmd == "finish":
        room.post(name, "final", content(args), evidence=args.evidence)
    return room.status()


def entrypoint():
    try:
        response = dispatch(parser().parse_args())
        print(json.dumps(response, ensure_ascii=False, indent=2))
        return 1 if response.get("action") == "error" else 0
    except (ValueError, OSError, adapters.AdapterError) as exc:
        print(f"agentic-team: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Interrupted. The room is preserved.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(entrypoint())
