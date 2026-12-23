# Review history

Each report describes a specific commit. Its filename follows `YYYY-MM-DD-<short-commit>.md`. Keep the original report unchanged after publication. Record the current disposition of each finding here. The report for `1dcb19f` was translated from Turkish before publication.

## Reviews

| Date | Commit | Original verdict | Report |
| --- | --- | --- | --- |
| 2026-12-23 | `49ec9e8` | Fix concurrent discussion questions, paused seat takeover, blocked-room control and CLI edge cases | [General review](2026-12-23-49ec9e8.md) |
| 2026-12-23 | `6632754` | Fix provider waits and the blocked room before publishing | [General review](2026-12-23-6632754.md) |
| 2026-12-20 | `5b60919` | Address vote integrity and cancellation | [General review](2026-12-20-5b60919.md) |
| 2026-12-20 | `6e87aee` | Fix installer issues before distribution | [Pre-publication review](2026-12-20-6e87aee.md) |
| 2026-12-19 | `1dcb19f` | Conditionally ready | [Independent review](2026-12-19-1dcb19f.md) |

## Findings

| ID | Severity | Finding | First seen | Status |
| --- | --- | --- | --- | --- |
| B01 | High | Starting a room fails in a Git checkout under the Codex sandbox | `1dcb19f` | Fixed in `de24081` |
| B02 | High | One missing member prevents a room from finishing | `1dcb19f` | Fixed in `de24081` |
| B03 | Medium | The manual join countdown starts too early in mixed teams | `1dcb19f` | Fixed in `de24081` |
| B04 | Medium | Editing a submitted delivery can block the room | `1dcb19f` | Fixed in `de24081` |
| B05 | Medium | A symlinked `~/.claude` blocks installation for every client | `1dcb19f` | Fixed in `de24081` |
| B06 | Medium | Questions can disrupt an automatic delivery | `1dcb19f` | Fixed in `de24081` |
| B07 | Low | An interrupted wait can leave a provider running | `1dcb19f` | Fixed in `de24081` |
| B08 | Low | Joining twice produces a misleading error | `1dcb19f` | Fixed in `de24081` |
| B09 | Low | The next action appears too late in long responses | `1dcb19f` | Fixed in `de24081` |
| B10 | Low | Invalid Unicode can crash a wait call | `1dcb19f` | Fixed in `de24081` |
| B11 | Low | Python 3.11 rejects some positions for `--as` | `1dcb19f` | Fixed in `de24081` |
| B12 | Medium | ZIP extraction can turn the skill symlink into plain text | `6e87aee` | Fixed in `fa470a9` |
| B13 | Medium | Shared skill directories can assign the same ID to two clients | `6e87aee` | Fixed in `fa470a9` |
| B14 | Low | Checkouts with spaces break the test provider executables | `6e87aee` | Fixed in `fa470a9` |
| B15 | High | An error response can count as a vote | `5b60919` | Fixed in `ab1083a` |
| B16 | High | Stopping a room leaves an automatic process running | `5b60919` | Fixed in `ab1083a` |
| B17 | Medium | A pending manual vote survives a pause | `5b60919` | Fixed in `ab1083a` |
| B18 | Medium | A failed automatic seat cannot be claimed while paused | `5b60919` | Fixed in `ab1083a` |
| B19 | Medium | An obsolete question marks a healthy member as failed | `5b60919` | Fixed in `ab1083a` |
| B20 | Medium | A polling deadline can hide a provider failure | `5b60919` | Fixed in `ab1083a` |
| B21 | Medium | Automatic invitations can change silently | `5b60919` | Fixed in `ab1083a` |
| B22 | Medium | Missing outputs can evade recovery before completion | `5b60919` | Fixed in `ab1083a` |
| B23 | Low | Invalid stored metadata passes replay checks | `5b60919` | Fixed in `ab1083a` |
| B24 | Low | Excessively nested JSON escapes provider error handling | `5b60919` | Fixed in `ab1083a` |
| B25 | Medium | A bad skill directory can leave a partial installation | `5b60919` | Fixed in `ab1083a` |
| B26 | Medium | A leftover helper can hold a provider turn open | `6632754` | Fixed in `6df22d5` |
| B27 | Low | An interrupt can be lost on macOS when the provider has just exited | `6632754` | Fixed in `6df22d5` |
| B28 | Medium | A legacy locale garbles room text | `6632754` | Fixed in `6df22d5` |
| B29 | Low | `wait` ignores `nohup` | `6632754` | Fixed in `6df22d5` |
| B30 | Medium | One replaced delivery blocks the whole room | `6632754` | Fixed in `6df22d5` |
| B31 | Low | Python 3.11 rejects a list item after the options | `6632754` | Fixed in `6df22d5` |
| B32 | Low | Text starting with `-h` exits successfully without being published | `6632754` | Fixed in `6df22d5` |
| B33 | Low | A symlink loop causes a traceback | `6632754` | Fixed in `6df22d5` |
| B34 | Low | A closed stdin causes a traceback | `6632754` | Fixed in `6df22d5` |
| B35 | Medium | An incoming question during discuss discards an automatic critique | `49ec9e8` | Fixed in `2b3e94a` |
| B36 | Medium | A cancelled hung automatic seat cannot be taken over manually while paused | `49ec9e8` | Fixed in `2b3e94a` |
| B37 | Low | A blocked room can be stopped and its failed seat reclaimed | `49ec9e8` | Fixed in `2b3e94a` |
| B38 | Low | Single-token `-h` text and abbreviated `--help` exit 0 without publishing | `49ec9e8` | Fixed in `2b3e94a` |
| B39 | Low | `test_interrupted_wait_reaps_provider[1]` fails when the runner ignores SIGHUP | `49ec9e8` | Fixed in `2b3e94a` |

## Verification

**`2b3e94a`** — B35–B39 were reproduced on `49ec9e8`. After fixes, all 127 tests and `scripts/check_package.py` (including offline mode with `UV_OFFLINE=1`) passed on macOS under Python 3.11.14 and 3.13.9. Ruff (`ruff check` and `ruff format --check`) and `git diff --check` passed. `test_interrupted_wait_reaps_provider[1]` passed under a runner environment with `SIGHUP` ignored. Linux, Python 3.12 and 3.14, hosted CI and live provider accounts were outside this verification.

**`6df22d5`** — Each finding was reproduced before its fix. All 124 tests passed on macOS under Python 3.11, 3.12, 3.13 and 3.14, and on Linux in a Python 3.12 container. The package check passed on macOS under Python 3.11 and in the same container. Ruff passed. The pinned action commits in the workflow match their release tags. Hosted CI and a live room with all three providers were outside this verification.

**`ab1083a`** — All 111 tests and the package check passed on macOS under Python 3.11.14, 3.12.13, 3.13.9 and 3.14.7. Ruff passed. All three installed skills validated. In an isolated project, the installed CLI ended an in-flight stand-in process on stop. The late write did not occur. A pre-pause submission was rejected after resume with the original message count intact. The offline example produced a report containing both reviews. This verification used no live providers or hosted runners.

**`fa470a9`** — A clean ZIP extracted into a path containing spaces passed 86 tests on each of Python 3.11.14, 3.12.13, 3.13.9 and 3.14.7 on macOS. The source package built a wheel containing the actual skill and license. The README installation procedure produced three skills in a temporary home. The offline room completed with two votes, two peer reviews and a final report. Ruff and actionlint passed locally. Hosted CI, Linux and live provider calls were outside this verification.

**`de24081`** — B01–B11 were reproduced on the original revision. After fixes, 72 tests passed on Python 3.11.14, 3.13.9 and 3.14.7. A room opened in a Git repository under the Codex workspace sandbox without changing `.git`. The installed CLI generated a report with two approvals and one missing participant. The fake provider exited after SIGTERM and SIGHUP. Linux and a live three-provider room were outside that verification.

## Adding a review

1. Review the target commit independently before reading prior conclusions.
2. Compare findings with this register. Reuse an existing ID for a recurring issue. Assign the next unused ID to a new issue and never recycle IDs.
3. Retest open issues on the new commit. Record each as open, fixed with a commit reference, or accepted with a reason.
4. Add the dated report, update both tables and describe the verification and its limits.
