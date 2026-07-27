"""Tests for bounded and injectable active network checks."""

from __future__ import annotations

import base64
from collections.abc import Sequence

from supportbundle.collectors.commands import CommandResult
from supportbundle.collectors.mock import MockCollector
from supportbundle.exceptions import CollectionError
from supportbundle.models import (
    CollectedData,
    CollectionProfile,
    NetworkCheckKind,
    NetworkCheckResult,
    NetworkCheckStatus,
)
from supportbundle.network_checks import (
    DEFAULT_NETWORK_CHECK_TIMEOUT_SECONDS,
    MockNetworkChecker,
    PowerShellNetworkChecker,
    get_default_network_checker,
)
from supportbundle.service import build_report


class QueueRunner:
    def __init__(self, results: list[CommandResult]) -> None:
        self._results = iter(results)
        self.calls: list[tuple[tuple[str, ...], float]] = []

    def run(self, args: Sequence[str], *, timeout_seconds: float) -> CommandResult:
        self.calls.append((tuple(args), timeout_seconds))
        return next(self._results)


class TickClock:
    def __init__(self, values: list[float]) -> None:
        self._values = iter(values)

    def __call__(self) -> float:
        return next(self._values)


class FailingRunner:
    def run(self, args: Sequence[str], *, timeout_seconds: float) -> CommandResult:
        del args, timeout_seconds
        raise CollectionError("probe timed out")


def test_powershell_checks_use_encoded_arguments_timeouts_and_durations() -> None:
    runner = QueueRunner(
        [
            CommandResult(("powershell.exe",), 0, "true", ""),
            CommandResult(("powershell.exe",), 0, "false", ""),
        ]
    )
    checker = PowerShellNetworkChecker(
        runner,
        "powershell.exe",
        clock=TickClock([1.0, 1.012, 2.0, 2.025]),
    )

    results = checker.check(MockCollector().collect())

    assert [result.kind for result in results] == [
        NetworkCheckKind.GATEWAY_REACHABILITY,
        NetworkCheckKind.DNS_RESOLUTION,
    ]
    assert [result.status for result in results] == [
        NetworkCheckStatus.PASSED,
        NetworkCheckStatus.FAILED,
    ]
    assert [result.duration_ms for result in results] == [12.0, 25.0]
    assert all(timeout == DEFAULT_NETWORK_CHECK_TIMEOUT_SECONDS for _, timeout in runner.calls)
    scripts = [base64.b64decode(args[-1]).decode("utf-16-le") for args, _ in runner.calls]
    assert "Test-Connection" in scripts[0]
    assert "192.0.2.1" in scripts[0]
    assert "Resolve-DnsName" in scripts[1]
    assert "example.com" in scripts[1]
    assert all("-EncodedCommand" in args for args, _ in runner.calls)


def test_missing_active_path_skips_both_checks_without_starting_process() -> None:
    runner = QueueRunner([])
    checker = PowerShellNetworkChecker(runner, "powershell.exe")
    data = MockCollector().collect().model_copy(update={"active_network_path": None})

    results = checker.check(data)

    assert [result.status for result in results] == [
        NetworkCheckStatus.SKIPPED,
        NetworkCheckStatus.SKIPPED,
    ]
    assert runner.calls == []


def test_process_failure_is_recorded_without_aborting_report() -> None:
    checker = PowerShellNetworkChecker(
        FailingRunner(),
        "powershell.exe",
        clock=TickClock([1.0, 1.01, 2.0, 2.02]),
    )

    results = checker.check(MockCollector().collect())

    assert all(result.status is NetworkCheckStatus.ERROR for result in results)
    assert all("timed out" in result.message for result in results)


def test_non_windows_default_checker_is_offline_mock() -> None:
    assert isinstance(get_default_network_checker("Linux"), MockNetworkChecker)


class FailedNetworkChecker:
    def check(self, data: CollectedData) -> tuple[NetworkCheckResult, ...]:
        assert data.active_network_path is not None
        return (
            NetworkCheckResult(
                kind=NetworkCheckKind.GATEWAY_REACHABILITY,
                status=NetworkCheckStatus.FAILED,
                target=str(data.active_network_path.gateway),
                duration_ms=5.0,
                message="Gateway reachability check failed.",
            ),
        )


def test_failed_network_check_becomes_a_diagnostic_finding() -> None:
    report = build_report(
        MockCollector(),
        profile=CollectionProfile.NETWORK,
        network_checker=FailedNetworkChecker(),
    )

    assert [finding.code for finding in report.diagnostics] == ["NETWORK_GATEWAY_UNREACHABLE"]
