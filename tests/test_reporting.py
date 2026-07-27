"""Tests for atomic report persistence and cleanup."""

from __future__ import annotations

from pathlib import Path

import pytest

from supportbundle.collectors.mock import MockCollector
from supportbundle.exceptions import ReportWriteError
from supportbundle.reporting import save_report
from supportbundle.service import build_report


def test_missing_unicode_output_directory_is_created(tmp_path: Path) -> None:
    output = (
        tmp_path
        / "\u043f\u0443\u0442\u044c \u0441 \u043f\u0440\u043e\u0431\u0435\u043b\u0430\u043c\u0438"
        / "bundle"
    )

    destination = save_report(build_report(MockCollector()), output)

    assert destination == output / "summary.json"
    assert destination.is_file()
    assert list(output.glob(".summary.*.tmp")) == []


def test_replace_failure_preserves_existing_report_and_cleans_temp_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = tmp_path / "bundle"
    output.mkdir()
    destination = output / "summary.json"
    destination.write_text("original report", encoding="utf-8")

    def fail_replace(source: Path, target: Path) -> None:
        del source, target
        raise PermissionError("destination is locked")

    monkeypatch.setattr("supportbundle.reporting.os.replace", fail_replace)

    with pytest.raises(ReportWriteError, match="destination is locked"):
        save_report(build_report(MockCollector()), output)

    assert destination.read_text("utf-8") == "original report"
    assert list(output.glob(".summary.*.tmp")) == []


def test_write_failure_removes_temporary_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = tmp_path / "bundle"

    def fail_fsync(file_descriptor: int) -> None:
        del file_descriptor
        raise OSError("simulated flush failure")

    monkeypatch.setattr("supportbundle.reporting.os.fsync", fail_fsync)

    with pytest.raises(ReportWriteError, match="simulated flush failure"):
        save_report(build_report(MockCollector()), output)

    assert not (output / "summary.json").exists()
    assert list(output.glob(".summary.*.tmp")) == []


def test_output_path_must_be_a_directory(tmp_path: Path) -> None:
    output = tmp_path / "not-a-directory"
    output.write_text("file", encoding="utf-8")

    with pytest.raises(ReportWriteError, match="not a directory"):
        save_report(build_report(MockCollector()), output)
