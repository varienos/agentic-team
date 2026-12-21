# agentic-team

Give **Codex, Claude Code and Antigravity** one task in a shared project. Each agent proposes a solution independently, challenges a teammate's proposal and votes on a plan. The coordinator assigns work, collects peer reviews and records the outcome in a Markdown report.

A local CLI manages the room. A skill in each chat follows the protocol. There is no background service or central API key. You can bring your existing chats into a room or let one chat launch the other CLIs.

> [!WARNING]
> **`--auto` runs the invited CLIs in YOLO mode.** They can write files and execute commands without asking. Automatic Codex sessions also disable their own sandbox. Use a disposable, externally isolated environment with no unrelated secrets. For your normal chat permissions, use [manual join](#bring-your-own-chats).

## Install

You need **macOS or Linux**, **Python 3.11+** and [uv](https://docs.astral.sh/uv/getting-started/installation/). From the root of this checkout, run the following in a terminal.

```sh
uv tool install .
agentic-team --version
agentic-team install
```

The first command installs the CLI. The last installs the skills for your user account. Run [`uv tool update-shell`](https://docs.astral.sh/uv/concepts/tools/) and open a new terminal if the executable is missing from `PATH`. Start a new chat if the skill does not appear.

| Client | Skill in chat | Executable for `--auto` | Installed skill directory |
| --- | --- | --- | --- |
| Codex | `$agentic-team` | `codex` | `~/.agents/skills/agentic-team/` |
| Claude Code | `/agentic-team` | `claude` | `~/.claude/skills/agentic-team/` |
| Antigravity | `/agentic-team` | `agy` | `~/.gemini/config/skills/agentic-team/` |

Install and sign in to the clients you use separately. Antigravity uses the [Google skill directory](https://antigravity.google/docs/skills/) and the `agy` executable. Gemini CLI is not required.

### Try a room without a model account

From this checkout, run `python3 examples/offline_room.py` after installing the CLI. It uses scripted participants in a temporary directory, takes a vote, completes the reviews and prints the final report. It makes no model calls and removes the temporary room on exit.

## Bring your own chats

1. Open the **same local project directory** in each client. In Codex, give the team a task.

   ```text
   $agentic-team Review the CSV importer for duplicate rows. Agree on a fix and propose regression tests. Do not edit the project.
   ```

2. Copy the returned room ID. In Claude Code and Antigravity, use the invitation below, replacing `AT-001` with that ID. You only need to describe the task once.

   ```text
   /agentic-team join AT-001
   ```

3. Keep the conversations active. Once two members have joined, a 60-second countdown starts. Each new member resets it. To start earlier, tell the coordinator `$agentic-team go AT-001`.

The chat that created the room coordinates it. Two participants are enough. A third participant can join until the roster freezes.

## Launch teammates from one chat

Use **one** of these prompts in the starting chat. The project directory is the one you want the team to work in.

| Start in | Prompt |
| --- | --- |
| Codex | `$agentic-team --auto claude,antigravity Review the CSV importer and propose regression tests.` |
| Claude Code | `/agentic-team --auto codex,antigravity Review the CSV importer and propose regression tests.` |
| Antigravity | `/agentic-team --auto codex,claude Review the CSV importer and propose regression tests.` |

Only the named teammates start automatically. Spell out `--auto` in full. Repeated flags combine the invitations. `agy` is shorthand for `antigravity` in `--auto`. Automatic members count immediately. You can mix methods using `--auto agy --join-timeout 300` in Codex to give a Claude chat five minutes to join.

The coordinator's `wait` calls run one provider turn at a time. Each turn starts a new process with the room context. Your other open chats keep their history and permissions. Provider authentication, usage limits, billing and network access still apply. A room can make multiple requests per provider.

An automatic turn can run for as long as the provider needs. The `wait --timeout` option controls room polling only. During a long call, use `agentic-team status AT-001` in another terminal to check progress. To cancel the call and pause the room, run `agentic-team stop AT-001 --as codex` with your room ID and coordinator name.

> [!IMPORTANT]
> A room directory separates contributions by convention. It provides no filesystem isolation. Providers can receive the task, messages, file contents and tool output. Read the [security guide](SECURITY.md) before using automatic peers.

## What happens in a room?

1. **Propose and discuss.** Proposals remain hidden through the CLI until everyone has contributed. Each member then reviews another proposal.
2. **Decide.** The coordinator drafts a plan and assigns work. Approval requires a strict majority of the original roster. Two members need both votes. Three need two. After two failed drafts the team asks for new direction.
3. **Deliver and review.** Members submit their work in separate directories. Each delivery gets a peer review. Only the coordinator integrates changes within the scope you authorized.
4. **Finish.** The coordinator records the decision, dissent, work, verification and remaining limitations. A completed room means a report was submitted. Check the verification section for actual test results.

Open **`.agentic-team/AT-001/result.md`** in your project to read the final report.

```text
.agentic-team/AT-001/
├── task.md                    Original task
├── room.json                  Membership, permissions and progress
├── messages/                  Ordered proposals, questions, votes and reviews
├── decisions/                 Drafts and vote totals
├── workspace/<member>/        Per-member artifacts and accepted delivery
└── result.md                  Final report
```

## Monitor and recover

In the coordinator chat, use the same skill prefix you used to start. From a terminal, inspect the room without driving any provider.

```sh
agentic-team status AT-001
agentic-team --project /path/to/project status AT-001
```

| Situation | Coordinator chat in Codex |
| --- | --- |
| Check whose turn it is, votes, errors and the `yolo` list | `$agentic-team status AT-001` |
| Pause the room, cancel automatic turns and discard late replies | `$agentic-team stop AT-001` |
| Continue after an interruption or repair missing reports | `$agentic-team resume AT-001` |
| Permanently remove an unavailable member from future turns | `$agentic-team skip AT-001 claude Quota exhausted` |

If an automatic call fails, fix login or connectivity and resume. Alternatively, use `join AT-001` in that client's open chat to take over its failed seat, then resume the coordinator. You can take over a failed seat while the room is paused. After a pause, the skill gets a fresh turn before submitting more work. Use `skip` only when recovery is impractical. It preserves prior votes and requires the original majority to remain active.

For terminal automation, see the [protocol and CLI reference](PROTOCOL.md). For example, `agentic-team start --as lead "Review the CSV importer"` creates a room. The skill or another client must advance it.

## Update

After updating this checkout, run both commands again.

```sh
uv tool install --reinstall .
agentic-team install
```

The installer respects local edits. Move any customized skill to a safe location before replacing it. An unchanged Gemini CLI command from an older installation is preserved as `agentic-team.toml.disabled`. Existing rooms retain their recorded permissions.

## Development

See [Contributing](CONTRIBUTING.md) for the test and packaging checks. The runtime uses only the Python standard library. The project is available under the [MIT License](LICENSE).

The design draws on [agmsg](https://github.com/fujibee/agmsg), [Squad](https://github.com/mco-org/squad), [LLM Council](https://github.com/karpathy/llm-council) and [Agent Mail](https://github.com/Dicklesworthstone/mcp_agent_mail).
