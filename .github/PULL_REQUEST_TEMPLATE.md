## Problem

<!-- What goes wrong today, and the smallest example that shows it. Link an issue if there is one. -->

## Change

<!-- What you changed and why this approach. -->

## Verification

<!-- List the checks you ran and their results. Say which used stand-ins and which used live providers. -->

- [ ] `uv run --locked pytest -q`
- [ ] `uv run --locked ruff check .` and `uv run --locked ruff format --check .`
- [ ] `uv run --locked python scripts/check_package.py`
- [ ] Added a regression test for a fix
- [ ] Updated the README, protocol and skill for user-visible changes
- [ ] No room files, credentials or local paths in the diff
