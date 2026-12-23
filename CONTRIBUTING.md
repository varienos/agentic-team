# Contributing to agentic-team

Keep the protocol small, the default workflow local and the Python runtime free of third-party dependencies. A reviewer should be able to reproduce your change without a provider account.

## Development setup

Use macOS or Linux with Python 3.11 or newer and [uv](https://docs.astral.sh/uv/getting-started/installation/). Fork the repository, clone your fork and run the same checks as CI.

```sh
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest -q
uv run --locked python scripts/check_package.py
```

The test suite uses temporary projects and local stand-ins for provider executables. The package check builds a source distribution and wheel, installs the wheel in a fresh environment, writes skills under a temporary home directory and runs a complete offline room. It needs a working Python build environment. After dependencies are cached you can set `UV_OFFLINE=1` for offline verification.

To walk through the CLI flow, run `uv run --locked python examples/offline_room.py`. To format changes, run `uv run --locked ruff format .`. When intentionally changing dependencies, update `uv.lock` with `uv lock` and review the diff.

## Where to make changes

| Area | Entry point |
| --- | --- |
| Command parsing and JSON output | [cli.py](src/agentic_team/cli.py) |
| Voting, turn order and visibility | [protocol.py](src/agentic_team/protocol.py) |
| File locks, message replay and reports | [room.py](src/agentic_team/room.py) |
| Automated turns and provider processes | [driver.py](src/agentic_team/driver.py) and [adapters](src/agentic_team/adapters/) |
| Shared instructions and user installation | [SKILL.md](skills/agentic-team/SKILL.md) and [install.py](src/agentic_team/install.py) |
| Package version | [`__init__.py`](src/agentic_team/__init__.py) |

Edit the canonical skill in `skills/agentic-team/`. The wheel includes a copy automatically. Running `agentic-team install` directly writes to your user account. Use the isolated package check to test installation.

## Before submitting

Open an [issue](https://github.com/varienos/agentic-team/issues) first for a new provider or a protocol change. Follow the [code of conduct](CODE_OF_CONDUCT.md).

- Describe the problem and the smallest example that demonstrates it. Include a regression test for a fix.
- Preserve replay of previously accepted messages and the permissions recorded in existing rooms. Test failure and recovery paths as well as successful turns.
- For a new provider, use a fixed argument list, pass prompts through stdin and parse only the final response. Test the flags, malformed responses, timeouts and redaction with a fake executable.
- Keep the [README](README.md), [protocol](PROTOCOL.md) and skill consistent with user-visible behavior. Record which checks actually ran. Distinguish simulated tests from live provider runs.
- Review `git diff --check` and the staged changes. Exclude room files, credentials and local paths. See [Security](SECURITY.md) for responsible reporting.
