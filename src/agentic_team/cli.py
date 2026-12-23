"""Command line for humans and skills. JSON on stdout, errors on stderr."""

import argparse
import io
import json
import math
import signal
import sys
from pathlib import Path

from . import __version__, adapters
from .driver import wait
from .install import install_skills
from .protocol import MAX_TEXT, require
from .room import JOIN_DELAY, Room

VALUE_FLAGS = frozenset(
    {
        "--project",
        "--as",
        "--epoch",
        "--join-timeout",
        "--auto",
        "--timeout",
        "--to",
        "--reply-to",
        "--evidence",
    }
)


class TeamParser(argparse.ArgumentParser):
    def parse_args(self, args=None, namespace=None):
        args = sys.argv[1:] if args is None else list(args)
        skip = 0
        for arg in args:
            if skip:
                skip -= 1
            elif arg == "--":
                break
            elif arg == "--assign":
                skip = 2
            elif arg in VALUE_FLAGS:
                skip = 1
            # argparse reads "-h..." as -h and exits with 0 without publishing the text.
            elif arg.startswith("-h") and arg != "-h":
                self.error("pass text starting with -h on stdin or after --")
        parsed, extra = self.parse_known_args(args, namespace)
        # Before Python 3.13, a flag between required and optional positionals
        # can leave the last argument unconsumed in a subcommand.
        if getattr(parsed, "content", False) is None:
            if len(extra) == 2 and extra[0] == "--":
                parsed.content = extra[1]
                extra.clear()
            elif (
                len(extra) == 1
                # A mistyped flag has no spaces. A Markdown list item does.
                and (not extra[0].startswith("-") or " " in extra[0])
            ):
                parsed.content = extra.pop()
        if extra:
            self.error("unrecognized arguments: " + " ".join(extra))
        return parsed


def parser():
    p = TeamParser(
        prog="agentic-team", description="Project-local agent collaboration", allow_abbrev=False
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument("--project", type=Path, default=Path.cwd(), help="Shared project directory")
    commands = p.add_subparsers(required=True, dest="command")
    commands.add_parser(
        "install", help="Install skills for Codex, Claude Code and Antigravity", allow_abbrev=False
    )

    def sub(cmd, description, *, text=False):
        # Require complete flag names across all subcommands (e.g. --auto, --help).
        child = commands.add_parser(cmd, help=description, allow_abbrev=False)
        if cmd != "start":
            child.add_argument("room", metavar="AT-NNN")
        if cmd != "status":
            child.add_argument("--as", dest="member", required=True, help="Your member ID")
        if cmd in ("send", "draft", "vote", "finish"):
            child.add_argument(
                "--epoch", type=int, default=0, help="Epoch from wait (required after a pause)"
            )
        if text:
            child.add_argument("content", nargs="?", help="Text, or read stdin if omitted")
        return child

    start = sub("start", "Open a room with a task", text=True)
    start.add_argument(
        "--join-timeout", type=int, default=JOIN_DELAY, help="Seconds after last join (default 60)"
    )
    start.add_argument(
        "--auto",
        action="append",
        default=[],
        metavar="PEER[,PEER...]",
        help="Run claude, antigravity (agy) or codex in YOLO mode. This also disables the Codex sandbox.",
    )
    sub("join", "Register a manual participant")
    sub("status", "Show members, actions and votes")
    sub("go", "Freeze the roster early")
    skip = sub("skip", "Record an unavailable member without reducing the majority")
    skip.add_argument("peer")
    skip.add_argument("content", nargs="?", help="Reason, or read stdin")
    sub("stop", "Pause the room")
    sub("resume", "Unpause or retry failed automatic turns")
    inbox = sub("wait", "Wait for your next turn, driving auto members as coordinator")
    inbox.add_argument(
        "--timeout",
        type=float,
        default=90,
        help="Room polling seconds (default 90). Active provider calls have no time limit.",
    )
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
    require(sys.stdin and not sys.stdin.isatty(), "Supply text as an argument or on stdin")
    # Allow one final newline and read one more character to detect overflow.
    return sys.stdin.read(MAX_TEXT + 2)


def dispatch(args):
    cmd = args.command
    if cmd == "install":
        return {"installed": [str(p) for p in install_skills()]}
    if cmd == "start":
        auto = [name.strip() for group in args.auto for name in group.split(",")]
        auto = ["antigravity" if name == "agy" else name for name in auto]
        for provider in auto:
            adapters.check_provider(provider)
        return Room.create(
            args.project, args.member, content(args), auto, join_timeout=args.join_timeout
        ).status()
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
    elif cmd == "skip":
        room.post(name, "skip", content(args), member=args.peer)
    elif cmd == "send":
        return room.post(
            name, args.kind, content(args), epoch=args.epoch, to=args.to, reply_to=args.reply_to
        )
    elif cmd == "draft":
        assignments = dict(args.assign)
        require(len(assignments) == len(args.assign), "Duplicate assignment")
        return room.post(
            name,
            "assignment",
            content(args),
            epoch=args.epoch,
            revision=args.revision,
            assignments=assignments,
        )
    elif cmd == "vote":
        return room.post(
            name,
            "vote",
            content(args),
            epoch=args.epoch,
            revision=args.revision,
            choice=args.choice,
        )
    elif cmd == "close-vote":
        return room.post(name, "close", "Ballot closed by coordinator", revision=args.revision)
    elif cmd == "finish":
        room.post(name, "final", content(args), epoch=args.epoch, evidence=args.evidence)
    return room.status()


def terminate(signum, _frame):
    # Unwind the adapter context so the whole provider process group is reaped.
    raise SystemExit(128 + signum)


def entrypoint():
    handlers = {}
    # The command contract is UTF-8. A legacy locale must not garble room text.
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors=stream.errors)
    try:
        args = parser().parse_args()
        if args.command == "wait":
            for sig in (signal.SIGTERM, signal.SIGHUP):
                # Under nohup a hangup is already ignored. Leave it that way.
                if signal.getsignal(sig) is not signal.SIG_IGN:
                    handlers[sig] = signal.signal(sig, terminate)
        response = dispatch(args)
        print(json.dumps(response, ensure_ascii=False, indent=2))
        return 1 if response.get("action") == "error" else 0
    except (ValueError, OSError, RuntimeError, adapters.AdapterError) as exc:
        # Before Python 3.13, resolving a symlink loop raises RuntimeError.
        print(f"agentic-team: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Interrupted. The room is preserved.", file=sys.stderr)
        return 130
    finally:
        for sig, previous in handlers.items():
            signal.signal(sig, previous)


if __name__ == "__main__":
    sys.exit(entrypoint())
