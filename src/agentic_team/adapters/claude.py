"""Claude Code print mode with automatic tool approval for this process."""

import json

ARGS = (
    "-p",
    "--output-format",
    "json",
    "--dangerously-skip-permissions",
    "--no-session-persistence",
)

# Resuming a pre-upgrade room must preserve its original tool restrictions.
LEGACY_ARGS = (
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
