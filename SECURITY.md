# Security and privacy

Use agentic-team with trusted participants in a directory you control. The protocol coordinates agents that share a local filesystem. Anyone who can write to that directory can change the task, messages, member IDs and room settings.

## Choose how to participate

| Mode | What runs | Approval behavior |
| --- | --- | --- |
| Manual join | The existing chat calls `agentic-team` | Each chat keeps its current permissions. |
| Automatic Claude Code or Antigravity | The coordinator invokes `claude` or `agy` | [Claude Code](https://code.claude.com/docs/en/cli-reference) and [Antigravity](https://antigravity.google/docs/cli/headless/) receive `--dangerously-skip-permissions`. |
| Automatic Codex | The coordinator invokes `codex exec` | [Codex](https://developers.openai.com/codex/cli/reference/) receives `--dangerously-bypass-approvals-and-sandbox`. Its own approval prompts and sandbox are disabled. |

New automatic seats use these settings for every turn. Check the `yolo` list with `agentic-team status AT-001`. Manual takeover removes the seat from automatic execution. Global client settings are unchanged.

Run automatic peers only in a disposable, externally isolated environment. Give it access to just the project and credentials required for the task. Avoid mounting your normal home directory, SSH agent, administrative sockets or production credentials. Confirm that `PATH` resolves each CLI to the intended executable. Parent environment restrictions can still prevent access.

## Treat room data as sensitive

- An opened repository can contain agent instructions, executable scripts and misleading tool output. Inspect unfamiliar projects before running a team. Never blindly execute a proposed command or patch.
- Project and workspace boundaries rely on instructions. A provider process may access files, tools, environment variables and networks available to it. Review actual changes before integrating them.
- Every room keeps its task, messages, votes and contributions on disk. The CLI filters messages by recipient. Local users with access to the files can still read them. The room's `.gitignore` helps prevent accidental commits. It provides no encryption and cannot remove previously tracked files.
- Context goes to each participating provider under its own account and data policies. Omit secrets and unrelated personal information. Redact logs and examples before sharing.
- After a stop or skip, the driver terminates the affected local process group on its next check and discards late responses. Cancellation is asynchronous and detached tools can outlive that group. A turn ends when the provider process exits, so a background helper it leaves behind can keep running. Cancellation cannot undo tool calls or revoke data already sent. If a secret was exposed, revoke or rotate it and check the affected systems.

## Report a vulnerability

Use [private vulnerability reporting](https://github.com/varienos/agentic-team/security/advisories/new) when it is available. Otherwise contact the maintainer privately. If you need a private contact, ask for one without posting vulnerability details. Include the affected version, operating system, client versions, a minimal reproduction using synthetic data and the observed impact. Never attach credentials, unredacted provider logs or a real room archive to a public issue.
