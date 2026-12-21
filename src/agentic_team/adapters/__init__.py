"""Noninteractive local CLI clients. Never echo prompts or provider logs in errors."""

import math
import os
import shutil
import signal
import subprocess
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path

from . import antigravity, claude, codex

_CLIENTS = {"codex": codex, "claude": claude, "antigravity": antigravity}
PROVIDERS = tuple(_CLIENTS)
YOLO_PROVIDERS = frozenset({"codex", "claude", "antigravity"})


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
    try:
        with (
            subprocess.Popen(
                [executable, *args],
                cwd=cwd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            ) as process,
            ThreadPoolExecutor(max_workers=1) as pool,
        ):
            try:
                # Keep one uninterrupted pipe exchange, including for prompts larger
                # than the pipe buffer. The caller monitors room control changes.
                exchange = pool.submit(process.communicate, stdin, timeout=timeout)
                if cancelled is not None:
                    while not wait([exchange], timeout=0.2).done:
                        if cancelled():
                            raise AdapterError("Automatic turn cancelled")
                stdout, _ = exchange.result()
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
        hint = _exit_hint(name, stdout)
        raise AdapterError(f"{name} CLI exited with code {process.returncode}. {hint}")
    try:
        text = client.answer(stdout.decode("utf-8"))
    except (ValueError, RecursionError):
        raise AdapterError(f"{name} CLI returned an error or invalid response") from None
    if not isinstance(text, str) or not text.strip():
        raise AdapterError(f"{name} CLI returned no final answer")
    return text.strip()
