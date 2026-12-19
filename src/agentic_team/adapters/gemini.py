"""Gemini CLI appends -p's fixed instruction to the prompt on stdin."""

import json

ARGS = (
    "-p",
    "Respond to the request on stdin.",
    "--approval-mode",
    "plan",
    "--output-format",
    "json",
)


def answer(stdout: str) -> str:
    result = json.loads(stdout)
    if not isinstance(result, dict) or result.get("error"):
        raise ValueError("Gemini did not complete the request")
    return result.get("response")
