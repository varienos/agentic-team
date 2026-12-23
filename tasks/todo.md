# agentic-team v1

- [x] Local rooms, messaging and persistent state
- [x] Proposals, discussion, voting, delivery and verification
- [x] Three CLI adapters and automatic participation
- [x] Shared skill, installation and documentation
- [x] Concurrency, interruption, mixed-team and live Codex CLI trials
- [ ] Verify all three providers in one live room once Claude and Antigravity access is available

## Review · 19 December 2026

41 offline tests, Ruff and packaging passed. The CLI and three client entry points were installed at user level. Two skill files passed the validator. The Gemini TOML parsed. Packaged and installed instructions were compared with the source.

In a live example, a manually driven coordinator and an automatic Codex member exchanged 15 messages. The first draft ended 1–1 and the revised draft 2–0. The members reviewed each other's deliveries. A check outside the room passed all 11 generated assertions. A status query through the skill was also verified in a new Codex session.

The Claude Code session had expired. Gemini CLI rejected the request with the existing account or project configuration. Account and trust settings were not changed. Collaboration between three different providers was verified with stand-in CLI processes.

## Self-review · 19 December 2026

- [x] Validate the protocol when stored messages and votes are read again.
- [x] Handle an old delivery and an interrupted report write safely.
- [x] Reject oversized text on standard input without truncating it.
- [x] Check the regression tests, distribution package and installed command.

While the original 41 tests passed, the first 10 tests added for stored votes, deliveries, interruptions and the text limit exposed the faults. Together with a test that restores missing decision and delivery files, 52 tests passed. Ruff, packaging and skill validation succeeded.

The installed version rebuilt the report in a temporary copy of the earlier trial room. The 15 messages, the votes and the report content were preserved. The CLI rejected an invalid vote and an overlong task with exit code 1. This review made no live model calls.

## Independent review fixes

- [x] Installation and CLI compatibility for B01, B03, B05, B08, B09, B10 and B11
- [x] Missing member, delivery and question flows for B02, B04 and B06
- [x] Termination of an interrupted provider call for B07
- [x] Verification of Python versions, the real sandbox, the package and the installed CLI

B01–B11 were reproduced on the original version. 72 tests passed on Python 3.11.14, 3.13.9 and 3.14.7. Ruff, packaging and skill validation succeeded. A room opened in a Git repository inside the Codex workspace sandbox. Git status stayed clean.

With the installed CLI, two of three members approved a plan in a temporary project. The missing member was recorded with a reason. A local edit to a delivery was preserved and the room completed. The stand-in provider exited in the SIGTERM and SIGHUP trials. Installation through a symlink inside the home directory was verified twice. These trials used no real provider account.

## Antigravity and automatic member permissions

- [x] Antigravity CLI and Antigravity skill instead of Gemini CLI
- [x] YOLO for automatic Codex, Claude and Antigravity members, previous permissions in older rooms
- [x] Verification with stand-in processes, the package and installed commands

### Verification

84 tests passed on Python 3.11.14, 3.13.9 and 3.14.7. Ruff, packaging and three installed skills were verified. Each client was tried as coordinator with the installed command. Only the two automatic members appeared in each room's `yolo` list. `agy` and `antigravity` selected the same member. The old Gemini CLI command was backed up.

Antigravity and Codex each created a file in separate temporary directories without waiting for approval. The file contents were verified. A live run with all three could not be verified because the Claude Code session had expired. The shared decision and delivery flow passed with stand-in CLI processes.

## Prepare the repository for its first remote

- [x] Review tracked files, history, packaging and user-facing behavior.
- [x] Write an English quick start, protocol and contributor guidance.
- [x] Add repository hygiene rules and repeatable offline checks for the CLI and packaged skill.
- [x] Verify a clean checkout and record the results before any remote is configured.

### Review and verification

B12–B14 are documented in the [review register](../docs/reviews/README.md).
A ZIP of the exact tree committed as `fa470a9` passed the local test and package checks under Python 3.11–3.14 on macOS. The README installation flow ran in a temporary home. The CLI and provider stand-ins worked under a path containing spaces. No hosted workflow or live provider was run for this review.

## General review of 5b60919

- [x] Review the protocol, lifecycle, CLI, provider processes and packaging independently.
- [x] Reproduce findings with temporary rooms and add regression coverage.
- [x] Apply focused fixes, verify the installed workflow and record the results.

### Review and verification

Three independent reviews and local reproductions identified B15–B25. The [report](../docs/reviews/2026-12-20-5b60919.md) records the original findings. The [register](../docs/reviews/README.md) tracks the fixes and verification for `ab1083a`. The four Python versions each passed 111 tests and an isolated package installation. Local CLI checks used stand-ins for providers.

## Long-running automatic turns

- [x] Remove the default provider deadline while preserving explicit cancellation.
- [x] Document how room polling and provider runtimes differ.
- [x] Verify the installed CLI with a slow provider and the stop/resume tests.

### Review and verification

The new regression test caught the original 180-second deadline. Keep room polling independent from the time a provider needs to finish a turn. A local Antigravity stand-in slept for 185 seconds with a one-second polling interval. The installed CLI accepted its reply and advanced to discussion. A separate stop/resume check terminated the active process and accepted a fresh reply without removing the member. Python 3.11–3.14 each passed 112 tests. Ruff, package installation and generated skill checks passed.

## General review of 6632754

- [x] Review the whole project and reproduce each finding.
- [x] Fix B26–B34 with regression tests.
- [x] Run the suite on four Python versions and on Linux.
- [x] Add the repository address, community files and English translations.

### Review and verification

The [report](../docs/reviews/2026-12-23-6632754.md) describes the findings. The [register](../docs/reviews/README.md) records the fixes and the limits of the verification.

## General review of 49ec9e8

- [x] Re-review the project after the 49ec9e8 updates and reproduce each new finding.
- [x] Fix B35–B39 with regression tests and consistent documentation.
- [x] Verify the suite, Ruff and package installation on Python 3.11 and 3.13.
- [x] Record the review findings and verification limits before pushing.

### Review and verification

The [report](../docs/reviews/2026-12-23-49ec9e8.md) records B35–B39 against `49ec9e8`. The [register](../docs/reviews/README.md) tracks the fixes in `2b3e94a` and the verification limits.
