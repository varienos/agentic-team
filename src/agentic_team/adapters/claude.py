"""Claude Code print mode, with neither built-in nor MCP tools."""

import json

ARGS = (
    "-p",
    "--output-format",
    "json",
    "--permission-mode",
    "dontAsk",
    "--tools",
    "",
    "--strict-mcp-config",
    "--no-session-persistence",
)


def answer(stdout: str) -> str:
    result = json.loads(stdout)
    if isinstance(result, list):
        # Some versions emit a full event history even with --output-format json.
        if not result or not isinstance(result[-1], dict) or result[-1].get("type") != "result":
            raise ValueError("Missing final Claude result event")
        result = result[-1]
    if (
        not isinstance(result, dict)
        or result.get("is_error")
        or result.get("subtype", "success") != "success"
    ):
        raise ValueError("Claude did not complete the request")
    return result.get("result")
