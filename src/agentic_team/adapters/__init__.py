"""Noninteractive local CLI clients. Never echo prompts or provider logs in errors."""

import math
import os
import shutil
import signal
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryFile

from . import antigravity, claude, codex

_CLIENTS = {"codex": codex, "claude": claude, "antigravity": antigravity}
PROVIDERS = tuple(_CLIENTS)
YOLO_PROVIDERS = frozenset({"codex", "claude", "antigravity"})
POLL = 0.2  # Seconds between checks for a cancelled turn


class AdapterError(Exception):
    """Provider not available or failed to return a usable final answer."""


def _executable(name: str) -> str:
    if name not in _CLIENTS:
        raise AdapterError("Unsupported provider. Choose " + ", ".join(PROVIDERS))
    binary = "agy" if name == "antigravity" else name
    executable = shutil.which(binary)
    if not executable:
        raise AdapterError(f"{binary} CLI not found on PATH")
    return os.path.abspath(executable)


def check_provider(name: str) -> None:
    """Check installation without consuming a request or changing authentication."""
    _executable(name)


def _exit_hint(name: str, stdout: bytes) -> str:
    """Only fixed messages may reach the room, even on authentication failures."""
    if name == "claude" and b"Failed to authenticate: OAuth session expired" in stdout:
        return "OAuth session expired. Sign in again with Claude Code."
    return "Check CLI access and login."


def _kill(process: subprocess.Popen) -> None:
    """End the provider and the helpers in its group, then reap it."""
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        # Already gone. macOS refuses to signal a group that has exited but is unreaped.
        pass
    process.wait()


def invoke(
    name: str,
    prompt: str,
    cwd: Path,
    timeout: float | None = None,
    *,
    yolo: bool = True,
    cancelled: Callable[[], bool] | None = None,
) -> str:
    """Wait for a reply or cancellation unless the caller supplies a deadline."""
    executable = _executable(name)
    if timeout is not None and (not math.isfinite(timeout) or timeout <= 0):
        raise AdapterError("Timeout must be a positive finite number")
    if not prompt.strip():
        raise AdapterError("Prompt cannot be empty")
    client = _CLIENTS[name]
    args = client.ARGS if yolo else getattr(client, "LEGACY_ARGS", None)
    if not args:
        raise AdapterError("No automatic tool permissions recorded for this member")
    stdin = antigravity.request(prompt) if client is antigravity else prompt.encode("utf-8")
    if cancelled is not None and cancelled():
        raise AdapterError("Automatic turn cancelled")
    deadline = None if timeout is None else time.monotonic() + timeout
    try:
        # Unlinked files bound the turn by the provider process alone. A helper left
        # running can hold a pipe open and block the reader long after its parent exits.
        with TemporaryFile() as source, TemporaryFile() as sink:
            source.write(stdin)
            source.seek(0)
            process = subprocess.Popen(
                [executable, *args],
                cwd=cwd,
                stdin=source,
                stdout=sink,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            try:
                while True:
                    try:
                        process.wait(timeout=POLL)
                        break
                    except subprocess.TimeoutExpired:
                        if cancelled is not None and cancelled():
                            raise AdapterError("Automatic turn cancelled") from None
                        if deadline is not None and time.monotonic() >= deadline:
                            raise AdapterError(f"{name} CLI timed out after {timeout:g}s") from None
            except BaseException:
                _kill(process)
                raise
            # A leftover helper shares the file offset. Moving it could overwrite the reply.
            stdout = os.pread(sink.fileno(), os.fstat(sink.fileno()).st_size, 0)
    except OSError as exc:
        raise AdapterError(f"Cannot run {name} CLI (errno {exc.errno})") from None
    if process.returncode:
        hint = _exit_hint(name, stdout)
        raise AdapterError(f"{name} CLI exited with code {process.returncode}. {hint}")
    try:
        text = client.answer(stdout.decode("utf-8"))
    except (ValueError, RecursionError):
        raise AdapterError(f"{name} CLI returned an error or invalid response") from None
    if not isinstance(text, str) or not text.strip():
        raise AdapterError(f"{name} CLI returned no final answer")
    return text.strip()
