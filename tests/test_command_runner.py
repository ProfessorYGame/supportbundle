"""Negative and cross-platform tests for the external-process boundary."""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

from supportbundle.collectors.commands import SubprocessCommandRunner, _decode_output
from supportbundle.exceptions import CollectionError


def test_argument_vector_is_not_interpreted_by_a_shell() -> None:
    value = "literal & echo NOT_EXECUTED | $env:PATH"

    result = SubprocessCommandRunner().run(
        (sys.executable, "-c", "import sys; print(sys.argv[1])", value),
        timeout_seconds=5.0,
    )

    assert result.returncode == 0
    assert result.stdout.strip() == value
    assert result.stderr == ""


def test_timed_out_process_is_terminated(tmp_path: Path) -> None:
    marker = tmp_path / "should-not-exist.txt"
    script = (
        "import pathlib,sys,time; "
        "time.sleep(1.0); "
        "pathlib.Path(sys.argv[1]).write_text('still running', encoding='utf-8')"
    )

    with pytest.raises(CollectionError, match="timed out"):
        SubprocessCommandRunner().run(
            (sys.executable, "-c", script, str(marker)),
            timeout_seconds=0.1,
        )

    time.sleep(1.1)
    assert not marker.exists()


@pytest.mark.parametrize(
    ("encoded", "expected"),
    [
        ("Русский JSON".encode(), "Русский JSON"),
        ("Русский JSON".encode("utf-8-sig"), "Русский JSON"),
        ("Русский JSON".encode("utf-16"), "Русский JSON"),
        ("Русский JSON".encode("utf-16-le"), "Русский JSON"),
    ],
)
def test_output_decoder_handles_powershell_unicode(encoded: bytes, expected: str) -> None:
    assert _decode_output(encoded) == expected
