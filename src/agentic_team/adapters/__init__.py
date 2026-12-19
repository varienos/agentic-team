"""Noninteractive local CLI clients. Never echo prompts or provider logs in errors."""

import math
import os
import shutil
import signal
import subprocess
from pathlib import Path

from . import claude, codex, gemini

_CLIENTS = {"codex": codex, "claude": claude, "gemini": gemini}
PROVIDERS = tuple(_CLIENTS)


class AdapterError(Exception):
    """Provider not available or failed to return a usable final answer."""


def _executable(name: str) -> str:
    if name not in _CLIENTS:
        raise AdapterError("Unsupported provider. Choose " + ", ".join(PROVIDERS))
    executable = shutil.which(name)
    if not executable:
        raise AdapterError(f"{name} CLI not found on PATH")
    return os.path.abspath(executable)


def check_provider(name: str) -> None:
    """Check installation without consuming a request or changing authentication."""
    _executable(name)


def _exit_hint(name: str, code: int, stdout: bytes, stderr: bytes) -> str:
    """Only fixed messages may reach the room, even on authentication failures."""
    if name == "claude" and b"Failed to authenticate: OAuth session expired" in stdout:
        return "OAuth session expired. Sign in again with Claude Code."
    if name == "gemini":
        if code == 55 and b"not running in a trusted directory" in stderr:
            return "Gemini CLI does not trust this directory. Review workspace trust."
        if code == 1 and any(
            b"throwIneligibleOrProjectIdError" in data for data in (stdout, stderr)
        ):
            return "Check Gemini CLI account eligibility and Google Cloud project configuration."
    return "Check CLI access and login."


def invoke(name: str, prompt: str, cwd: Path, timeout: float = 180) -> str:
    """Run a single turn; the calling protocol interprets the answer."""
    executable = _executable(name)
    if not math.isfinite(timeout) or timeout <= 0:
        raise AdapterError("Timeout must be a positive finite number")
    if not prompt.strip():
        raise AdapterError("Prompt cannot be empty")
    client = _CLIENTS[name]
    try:
        with subprocess.Popen(
            [executable, *client.ARGS],
            cwd=cwd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE if name == "gemini" else subprocess.DEVNULL,
            start_new_session=True,
        ) as process:
            try:
                stdout, stderr = process.communicate(prompt.encode("utf-8"), timeout=timeout)
            except BaseException:
                # A CLI may have launched helpers which also hold open stdout.
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                raise
    except subprocess.TimeoutExpired:
        raise AdapterError(f"{name} CLI timed out after {timeout:g}s") from None
    except OSError as exc:
        raise AdapterError(f"Cannot run {name} CLI (errno {exc.errno})") from None
    if process.returncode:
        hint = _exit_hint(name, process.returncode, stdout, stderr or b"")
        raise AdapterError(f"{name} CLI exited with code {process.returncode}. {hint}")
    try:
        text = client.answer(stdout.decode("utf-8"))
    except ValueError:
        raise AdapterError(f"{name} CLI returned an error or invalid response") from None
    if not isinstance(text, str) or not text.strip():
        raise AdapterError(f"{name} CLI returned no final answer")
    return text.strip()
