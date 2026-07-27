"""Tests for stable CLI exit-code semantics."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from supportbundle.cli import app
from supportbundle.collectors.mock import MockCollector
from supportbundle.diagnostics import GIBIBYTE
from supportbundle.exceptions import CollectionError
from supportbundle.models import (
    CollectedData,
    CollectionSource,
    DiskInfo,
    MemoryInfo,
    VolumePurpose,
)

runner = CliRunner()


class ScenarioCollector:
    def __init__(self, scenario: str) -> None:
        self._scenario = scenario

    @property
    def source(self) -> CollectionSource:
        return CollectionSource.MOCK

    def collect(self) -> CollectedData:
        original = MockCollector().collect()
        if self._scenario == "ok":
            return original
        if self._scenario == "warning":
            disk = DiskInfo(
                name="C:",
                drive_letter="C:",
                mount_points=("C:\\",),
                filesystem="NTFS",
                label=None,
                total_bytes=100 * GIBIBYTE,
                free_bytes=5 * GIBIBYTE,
                health_status="Healthy",
                operational_status="OK",
                purpose=VolumePurpose.SYSTEM,
                is_system_volume=True,
                is_hidden=False,
            )
            return original.model_copy(update={"disks": (disk,)})
        memory = MemoryInfo(
            total_bytes=10_000,
            available_bytes=400,
            used_bytes=9_600,
            usage_percent=96.0,
        )
        return original.model_copy(update={"memory": memory})


@pytest.mark.parametrize(
    ("command", "scenario", "expected_exit_code"),
    [
        ("doctor", "ok", 0),
        ("doctor", "warning", 1),
        ("doctor", "critical", 2),
        ("collect", "ok", 0),
        ("collect", "warning", 1),
        ("collect", "critical", 2),
    ],
)
def test_diagnostic_exit_codes(
    command: str,
    scenario: str,
    expected_exit_code: int,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "supportbundle.cli.get_default_collector",
        lambda: ScenarioCollector(scenario),
    )
    arguments = [command]
    if command == "collect":
        arguments.extend(("--output", str(tmp_path / scenario)))

    result = runner.invoke(app, arguments)

    assert result.exit_code == expected_exit_code


def test_collect_returns_ten_for_invalid_output_configuration(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("supportbundle.cli.get_default_collector", MockCollector)
    output_file = tmp_path / "existing-file"
    output_file.write_text("not a directory", encoding="utf-8")

    result = runner.invoke(app, ["collect", "--output", str(output_file)])

    assert result.exit_code == 10
    assert "configuration failed" in result.stderr


@pytest.mark.parametrize("command", ["doctor", "collect"])
def test_collection_failure_returns_twenty(
    command: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_factory() -> MockCollector:
        raise CollectionError("PowerShell unavailable")

    monkeypatch.setattr("supportbundle.cli.get_default_collector", fail_factory)
    arguments = [command]
    if command == "collect":
        arguments.extend(("--output", str(tmp_path)))

    result = runner.invoke(app, arguments)

    assert result.exit_code == 20
    assert "PowerShell unavailable" in result.stderr
