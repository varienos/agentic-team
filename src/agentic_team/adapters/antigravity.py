"""Antigravity CLI (agy). One JSON user event in, one terminal result out."""

import json

ARGS = (
    "--input-format",
    "stream-json",
    "--output-format",
    "stream-json",
    "--no-server",
    "--disable-slash-commands",
    "--dangerously-skip-permissions",
)


def request(prompt: str) -> bytes:
    event = {"event": "user", "message": {"content": prompt}}
    return (json.dumps(event, ensure_ascii=False) + "\n").encode("utf-8")


def answer(stdout: str) -> str:
    result = None
    for line in stdout.split("\n"):
        if not line.strip():
            continue
        event = json.loads(line)
        if (
            not isinstance(event, dict)
            or result is not None
            or event.get("event") == "error"
            or event.get("error")
        ):
            raise ValueError("Invalid Antigravity event stream")
        if event.get("event") == "result":
            result = event.get("result")
            if (
                not isinstance(result, dict)
                or result.get("status") != "SUCCESS"
                or result.get("error")
            ):
                raise ValueError("Antigravity did not complete the turn")
    if result is None:
        raise ValueError("Missing Antigravity result")
    return result.get("response")
