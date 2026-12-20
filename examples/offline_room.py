"""Run an entire two-member room with the installed CLI and no model credentials."""

import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory


def demonstrate(project: Path) -> str:
    def cli(*args):
        command = ["agentic-team", "--project", str(project), *args]
        return json.loads(subprocess.check_output(command, encoding="utf-8"))

    room = cli("start", "--as", "lead", "How should we handle duplicate CSV rows?")["room"]
    cli("join", room, "--as", "tester")
    cli("go", room, "--as", "lead")

    def send(member, kind, content):
        turn = cli("wait", room, "--as", member, "--timeout", "0")
        if turn["action"] != kind:
            raise RuntimeError(f"Expected {kind}, received {turn['action']}")
        reply = ["--reply-to", turn["reply_to"]] if turn["reply_to"] else []
        cli("send", room, kind, content, "--as", member, "--epoch", str(turn["epoch"]), *reply)

    send("lead", "proposal", "Keep the first row for each ID.")
    send("tester", "proposal", "Return a warning for each repeated ID.")
    send("lead", "discussion", "Warnings need row numbers to be actionable.")
    send("tester", "discussion", "Keep the first occurrence in input order.")
    cli(
        "draft",
        room,
        "1",
        "Keep the first row and report later duplicates.",
        "--as",
        "lead",
        "--assign",
        "lead",
        "Write the rule.",
        "--assign",
        "tester",
        "Specify an example.",
    )
    for member in ("lead", "tester"):
        cli("vote", room, "1", "yes", "Preserves order and reports data loss.", "--as", member)
    send("lead", "result", "Emit a row only on its ID's first occurrence. Warn on later rows.")
    send("tester", "result", "For IDs A, B, A expect A, B and a warning on row 3.")
    send("lead", "review", "The example checks both ordering and warning position.")
    send("tester", "review", "The rule covers non-adjacent repetitions.")
    final = cli(
        "finish",
        room,
        "Keep the first occurrence and warn on later rows.",
        "--as",
        "lead",
        "--evidence",
        "The team reviewed one example. No importer was changed or tested.",
    )
    if final["phase"] != "complete":
        raise RuntimeError(f"Unexpected phase {final['phase']}")
    return (Path(final["path"]) / "result.md").read_text(encoding="utf-8")


if __name__ == "__main__":
    with TemporaryDirectory(prefix="agentic-team-demo-") as directory:
        print(demonstrate(Path(directory)))
