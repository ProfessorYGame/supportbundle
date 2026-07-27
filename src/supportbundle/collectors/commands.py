"""Safe external-command execution primitives."""

from __future__ import annotations

import locale
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from supportbundle.exceptions import CollectionError


@dataclass(frozen=True, slots=True)
class CommandResult:
    """Captured result of an external command."""

    args: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str


class CommandRunner(Protocol):
    """Injectable process boundary for collectors."""

    def run(self, args: Sequence[str], *, timeout_seconds: float) -> CommandResult:
        """Run a command with a mandatory positive timeout."""
        ...


class SubprocessCommandRunner:
    """Execute an argument vector directly and capture all output."""

    def run(self, args: Sequence[str], *, timeout_seconds: float) -> CommandResult:
        if not args:
            raise ValueError("args must not be empty")
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")

        command = tuple(args)
        try:
            completed: subprocess.CompletedProcess[bytes] = subprocess.run(
                command,
                capture_output=True,
                check=False,
                timeout=timeout_seconds,
                shell=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise CollectionError(
                f"External command timed out after {timeout_seconds:g} seconds: {command[0]}"
            ) from exc
        except OSError as exc:
            raise CollectionError(
                f"Could not start external command {command[0]!r}: {exc}"
            ) from exc

        return CommandResult(
            args=command,
            returncode=completed.returncode,
            stdout=_decode_output(completed.stdout),
            stderr=_decode_output(completed.stderr),
        )


def _decode_output(value: bytes) -> str:
    """Decode PowerShell output while tolerating legacy console encodings."""
    if value.startswith((b"\xff\xfe", b"\xfe\xff")):
        return value.decode("utf-16")
    if _looks_like_utf16(value):
        odd_control_ratio = sum(byte < 0x20 for byte in value[1::2]) / (len(value) / 2)
        encoding = "utf-16-le" if odd_control_ratio >= 0.5 else "utf-16-be"
        return value.decode(encoding)
    try:
        return value.decode("utf-8-sig")
    except UnicodeDecodeError:
        return value.decode(locale.getpreferredencoding(False), errors="replace")


def _looks_like_utf16(value: bytes) -> bool:
    """Detect BOM-less UTF-16 commonly emitted by Windows PowerShell 5.1."""
    if len(value) < 4 or len(value) % 2 != 0:
        return False
    even_bytes = value[::2]
    odd_bytes = value[1::2]
    even_control_ratio = sum(byte < 0x20 for byte in even_bytes) / len(even_bytes)
    odd_control_ratio = sum(byte < 0x20 for byte in odd_bytes) / len(odd_bytes)
    return (
        max(even_control_ratio, odd_control_ratio) >= 0.5
        and min(even_control_ratio, odd_control_ratio) < 0.2
    )
