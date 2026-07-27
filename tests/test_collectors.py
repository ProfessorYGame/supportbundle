"""Tests for process isolation and collector parsing."""

from __future__ import annotations

import subprocess
from collections.abc import Sequence
from importlib.resources import files
from typing import Any

import pytest

from supportbundle.collectors.commands import CommandResult, SubprocessCommandRunner
from supportbundle.collectors.factory import get_default_collector
from supportbundle.collectors.mock import MockCollector
from supportbundle.collectors.windows import POWERSHELL_SCRIPT, WindowsCollector
from supportbundle.exceptions import CollectionError
from supportbundle.models import CollectionSource


class FakeRunner:
    """Record a collector invocation and return a configured response."""

    def __init__(self, result: CommandResult) -> None:
        self.result = result
        self.args: tuple[str, ...] | None = None
        self.timeout_seconds: float | None = None

    def run(self, args: Sequence[str], *, timeout_seconds: float) -> CommandResult:
        self.args = tuple(args)
        self.timeout_seconds = timeout_seconds
        return self.result


def _mock_json() -> str:
    return files("supportbundle.data").joinpath("mock_snapshot.json").read_text("utf-8")


def test_windows_collector_uses_powershell_cim_and_a_timeout() -> None:
    runner = FakeRunner(CommandResult(("pwsh",), 0, _mock_json(), ""))
    collector = WindowsCollector(runner, "pwsh", timeout_seconds=12.5)

    data = collector.collect()

    assert data.windows.computer_name == "SUPPORT-TEST"
    assert runner.timeout_seconds == 12.5
    assert runner.args is not None
    assert runner.args[0] == "pwsh"
    assert "-NoProfile" in runner.args
    assert "Get-CimInstance" in runner.args[-1]
    assert "Get-NetAdapter" in runner.args[-1]
    assert "Get-Volume" in runner.args[-1]
    assert "wmic" not in runner.args[-1].casefold()


def test_windows_collector_reports_command_failure() -> None:
    runner = FakeRunner(CommandResult(("pwsh",), 1, "", "access denied"))

    with pytest.raises(CollectionError, match="access denied"):
        WindowsCollector(runner, "pwsh").collect()


def test_windows_collector_rejects_malformed_json() -> None:
    runner = FakeRunner(CommandResult(("pwsh",), 0, "not-json", ""))

    with pytest.raises(CollectionError, match="invalid diagnostic data"):
        WindowsCollector(runner, "pwsh").collect()


def test_subprocess_runner_passes_timeout_and_disables_shell(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    def fake_run(
        args: Sequence[str],
        **kwargs: Any,
    ) -> subprocess.CompletedProcess[bytes]:
        captured["args"] = args
        captured.update(kwargs)
        return subprocess.CompletedProcess(args, 0, stdout=b"ok", stderr=b"")

    monkeypatch.setattr(subprocess, "run", fake_run)

    result = SubprocessCommandRunner().run(("example", "--flag"), timeout_seconds=3.0)

    assert result.stdout == "ok"
    assert captured["timeout"] == 3.0
    assert captured["shell"] is False


def test_subprocess_runner_translates_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run(args: Sequence[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        del kwargs
        raise subprocess.TimeoutExpired(args, timeout=0.1)

    monkeypatch.setattr(subprocess, "run", fake_run)

    with pytest.raises(CollectionError, match="timed out"):
        SubprocessCommandRunner().run(("example",), timeout_seconds=0.1)


def test_non_windows_factory_uses_mock_data() -> None:
    collector = get_default_collector("Linux")

    assert isinstance(collector, MockCollector)
    assert collector.source is CollectionSource.MOCK
    assert collector.collect().network_adapters


def test_powershell_source_is_read_only_and_avoids_legacy_wmic() -> None:
    lowered = POWERSHELL_SCRIPT.casefold()
    mutating_commands = (
        "set-ciminstance",
        "set-dnsclient",
        "set-net",
        "new-ciminstance",
        "new-net",
        "remove-ciminstance",
        "remove-net",
        "restart-computer",
        "restart-netadapter",
    )

    assert "get-ciminstance" in lowered
    assert "get-netipconfiguration" in lowered
    assert "wmic" not in lowered
    assert not any(command in lowered for command in mutating_commands)
