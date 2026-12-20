"""Codex sends progress to stderr and the final answer to stdout."""

ARGS = (
    "exec",
    "--ephemeral",
    "--dangerously-bypass-approvals-and-sandbox",
    "--skip-git-repo-check",
    "-",
)
LEGACY_ARGS = ("exec", "--ephemeral", "--sandbox", "read-only", "--skip-git-repo-check", "-")


def answer(stdout: str) -> str:
    return stdout
