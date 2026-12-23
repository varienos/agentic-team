# agentic-team protocol v1

Each room belongs to a single local project directory. Every client runs the same CLI against that directory. The CLI validates the order of turns, updates the log under a file lock and derives the next action from accepted messages.

Use [the offline example](examples/offline_room.py) for a complete client that runs without a model account.

## Command contract

```sh
agentic-team [--project PATH] COMMAND [OPTIONS]
```

- The project defaults to the current directory. Put `--project` **before** the subcommand.
- State and message commands print JSON on stdout. A successful command exits with code 0. An invalid operation prints a diagnostic on stderr and exits with code 1. An automatic turn failure returns an `error` action as JSON and exits with code 1. Invalid CLI syntax exits with code 2.
- Use the room ID returned by `start`. Member IDs start with a lowercase ASCII letter, followed by lowercase letters, digits, underscores or hyphens. The maximum is 40 characters. `all` is reserved for broadcasts.
- A command's positional message can come from stdin. Text must be nonempty UTF-8 and may contain up to 64,000 characters, excluding one final newline. Pass long or untrusted text through stdin. Never evaluate room text as shell code.

## Open a room

```sh
agentic-team start --as lead --join-timeout 300 "Design duplicate-row handling"
agentic-team join AT-001 --as tester
agentic-team go AT-001 --as lead
agentic-team status AT-001
agentic-team wait AT-001 --as lead --timeout 90
```

`start` creates the room and registers its coordinator. At least two members must join. The roster freezes after 60 seconds by default, counted from the most recent join. `--join-timeout` accepts an integer from 1 to 86,400 seconds. The CLI checks the deadline on the next operation. The coordinator can freeze the roster early with `go`.

`status` is read-only. It reports `phase`, the original `members`, current `active` members, `skipped` members and reasons, `auto`, `yolo`, `actions`, `failures`, ballots and the room path. `starts_at` is a Unix timestamp when a countdown is running.

## Drive the protocol

A client repeatedly calls `wait`, handles the returned `action` and calls `wait` again. Use the returned `to`, `reply_to` and `revision` values. The CLI does not keep a background service running. A timeout of zero checks the current turn without starting an automatic call.

**Use the epoch from the same turn.** Pass `--epoch N` to `send`, `draft`, `vote` and `finish`, where N is the `epoch` returned by `wait`. It defaults to zero and increases on every `stop`. After a pause, submissions without the current epoch fail. Discard stale replies and request a fresh turn before continuing.

In the table, prefix commands with `agentic-team`. Replace `ROOM`, `ME`, `PEER`, `ID`, `REV` and `N` with the actual values.

| Action | Response |
| --- | --- |
| `proposal` | `send ROOM proposal "Approach" --as ME --epoch N` |
| `discussion` | `send ROOM discussion "Critique" --reply-to ID --as ME --epoch N` |
| `draft` | `draft ROOM REV "Plan" --assign ME "Task" --assign PEER "Task" --as ME --epoch N` |
| `vote` | `vote ROOM REV yes "Reason" --as ME --epoch N` or vote `no` |
| `result` | `send ROOM result "Delivery and evidence" --as ME --epoch N` |
| `review` | `send ROOM review "Findings" --reply-to ID --as ME --epoch N` |
| `reply` | `send ROOM reply "Answer" --to PEER --reply-to ID --as ME --epoch N` |
| `finish` | `finish ROOM "Outcome" --evidence "Checks and limitations" --as ME --epoch N` |
| `wait` | Poll again while the conversation is active. |
| `error` | Inspect `failures` and recover the affected seat. |
| `stopped`, `blocked`, `skipped`, `complete` | End this participant's loop. |

### Phases and decisions

1. **Think.** Members submit independent proposals. The CLI hides other proposals until all active members have submitted.
2. **Discuss.** Each member critiques the preceding member in roster order. The first reviews the last. Use `objection` instead of `discussion` to record dissent.
3. **Decide.** The coordinator assigns exactly one task per active member. Each member casts one vote per revision. A ballot closes when all active members vote. The coordinator can close it early with `close-vote ROOM REV --as ME` at the user's request. Approval always takes `floor(original roster size / 2) + 1` yes votes. The first rejection opens a second draft. A second rejection ends in `blocked`. Ask the user for new direction.
4. **Execute.** Work under `workspace/ME/`. The CLI reserves `result.md` for the accepted delivery. Include enough detail in the message for peer review, even when you create extra artifacts.
5. **Review.** Each submitted delivery needs a peer review. Reviews pass to the next available member in roster order. The coordinator integrates authorized work after reviews and submits the outcome and evidence. `complete` records that submission. Clients remain responsible for verifying the work.

During discussion and execution, use `send ROOM question "Question" --to PEER --as ME --epoch N` or `send ROOM progress "Update" --as ME --epoch N [--to PEER]`. A sender may have one open question per recipient. Incoming questions are answered in order, including while the recipient is waiting for another reply. A discussion or result already in progress can be accepted before answering a newly arrived question.

### Automatic participants

Only an explicit `start --auto claude,antigravity --as codex "Task"` or equivalent list registers automatic members. `agy` maps to the member ID `antigravity`. Use the full `--auto` flag. Repeating it combines the lists. Neither duplicates nor the coordinator may appear in the list. Membership starts at room creation.

The coordinator's `wait` drives one automatic turn at a time. The CLI sets no deadline on a provider call. A turn that starts before the polling deadline can finish after it. The driver records the reply or provider error before checking whether to start another turn. Use `status` from a second terminal to inspect the room or `stop` to interrupt a call. Provider and host limits still apply.

**New automatic members run in YOLO mode.** Claude Code and Antigravity use `--dangerously-skip-permissions`. Codex uses `--dangerously-bypass-approvals-and-sandbox`. Older rooms without a `yolo` field retain their previous restrictions. See [Security](SECURITY.md) for the trust boundary.

Adapters start a process in the member's workspace and send context on stdin. A vote must begin with `YES` or `NO` on its own line, followed by a reason. Once per room, an automatic member may begin a result turn with `QUESTION member` and put the question on the next line. Other output becomes the requested contribution. The CLI does not execute the response.

## Pause, recover or skip

- **Pause.** `stop ROOM --as ME` pauses a room. The driver ends the current automatic process group on its next cancellation check and discards late replies. A previous polling loop cannot restart an automatic turn after a quick resume. Commands already executed by a provider may have affected files or external services.
- **Recover access.** Fix authentication or connectivity, then run `resume ROOM --as ME` as coordinator. To take over a failed automatic seat manually, or any automatic seat while the room is paused, use `join ROOM --as ME` with that exact member ID in an open chat before resuming. The seat leaves the `auto` and `yolo` lists and retains its votes.
- **Skip permanently.** On explicit user request, the coordinator may run `skip ROOM PEER "Reason" --as ME` after the roster freezes. Resume a paused room first. The original majority must remain active. Skipping cancels that seat's automatic turn, preserves votes and deliveries, cancels affected questions and reassigns outstanding reviews. The report records the reason and any missing delivery. This cannot be undone.
- **Repair files.** If `status` shows `recovery`, the coordinator runs `resume ROOM --as ME`. The log can restore missing decision files and accepted deliveries in any phase, plus the final report after completion. Never resubmit an accepted message. An interrupted call that produced no committed message may be retried.
- **Resolve a delivery conflict.** Move a conflicting `workspace/ME/result.md` aside before submission. Edits made after acceptance are preserved, including a replaced or linked file. The accepted message remains authoritative. When generating the report, the CLI links to the message if the local file differs. Extra artifacts cannot be reconstructed from the log.

## Storage and replay

Room files live under `.agentic-team/AT-001/`. The task is in `task.md`. The roster and checkpoint are in `room.json`. The CLI writes messages atomically under a lock, replays them in sequence and rejects invalid events. A message at `messages/msg-000042.json` might contain the following data.

```json
{
  "version": 1,
  "room": "AT-001",
  "id": "msg-000042",
  "from": "claude",
  "to": "antigravity",
  "type": "question",
  "reply_to": null,
  "content": "Can you test empty input?",
  "timestamp": 1797672550.7
}
```

Timestamps are Unix seconds. Assignments add `revision` and `assignments`. Votes add `revision` and `choice`. A ballot closure adds `revision`. A skip adds `member` and uses `content` for the reason. The final message adds `evidence`. Decision snapshots live in `decisions/v1.json` and, if needed, `decisions/v2.json`. The integrated report is `result.md` in the room root.

Clients see their own messages, broadcasts and messages addressed to them. Local users with filesystem access can read the underlying files. Member IDs are self-declared. A vote never grants permissions beyond the user's instructions.
