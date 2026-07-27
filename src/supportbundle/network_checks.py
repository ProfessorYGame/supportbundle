"""Opt-in, bounded network diagnostics for network and full profiles."""

from __future__ import annotations

import base64
import platform
from collections.abc import Callable
from time import perf_counter
from typing import Protocol

from supportbundle.collectors.commands import CommandResult, CommandRunner, SubprocessCommandRunner
from supportbundle.collectors.windows import find_powershell_executable
from supportbundle.exceptions import CollectionError
from supportbundle.models import (
    CollectedData,
    NetworkCheckKind,
    NetworkCheckResult,
    NetworkCheckStatus,
)

DNS_PROBE_HOSTNAME = "example.com"
DEFAULT_NETWORK_CHECK_TIMEOUT_SECONDS = 5.0

_GATEWAY_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try {
    $success = [bool](Test-Connection -ComputerName '__TARGET__' -Count 1 -Quiet)
} catch {
    $success = $false
}
if ($success) { [Console]::Out.Write('true') } else { [Console]::Out.Write('false') }
""".strip()

_DNS_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try {
    $record = Resolve-DnsName -Name '__TARGET__' -DnsOnly -ErrorAction Stop |
        Where-Object { $_.IPAddress } |
        Select-Object -First 1
    $success = $null -ne $record
} catch {
    $success = $false
}
if ($success) { [Console]::Out.Write('true') } else { [Console]::Out.Write('false') }
""".strip()


class NetworkChecker(Protocol):
    """Testable interface for opt-in active network checks."""

    def check(self, data: CollectedData) -> tuple[NetworkCheckResult, ...]:
        """Run bounded checks against the selected active network path."""
        ...


class MockNetworkChecker:
    """Deterministic, offline network-check implementation for non-Windows hosts."""

    def check(self, data: CollectedData) -> tuple[NetworkCheckResult, ...]:
        if data.active_network_path is None:
            return _skipped_results()
        return (
            NetworkCheckResult(
                kind=NetworkCheckKind.GATEWAY_REACHABILITY,
                status=NetworkCheckStatus.PASSED,
                target=str(data.active_network_path.gateway),
                duration_ms=0.0,
                message="Gateway reachability check succeeded.",
            ),
            NetworkCheckResult(
                kind=NetworkCheckKind.DNS_RESOLUTION,
                status=NetworkCheckStatus.PASSED,
                target=DNS_PROBE_HOSTNAME,
                duration_ms=0.0,
                message="DNS resolution check succeeded.",
            ),
        )


class PowerShellNetworkChecker:
    """Run Windows gateway and DNS probes through bounded PowerShell calls."""

    def __init__(
        self,
        runner: CommandRunner,
        powershell_executable: str,
        *,
        timeout_seconds: float = DEFAULT_NETWORK_CHECK_TIMEOUT_SECONDS,
        clock: Callable[[], float] = perf_counter,
    ) -> None:
        if not powershell_executable:
            raise ValueError("powershell_executable must not be empty")
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        self._runner = runner
        self._powershell_executable = powershell_executable
        self._timeout_seconds = timeout_seconds
        self._clock = clock

    def check(self, data: CollectedData) -> tuple[NetworkCheckResult, ...]:
        path = data.active_network_path
        if path is None:
            return _skipped_results()
        return (
            self._run(
                NetworkCheckKind.GATEWAY_REACHABILITY,
                str(path.gateway),
                _GATEWAY_SCRIPT,
            ),
            self._run(NetworkCheckKind.DNS_RESOLUTION, DNS_PROBE_HOSTNAME, _DNS_SCRIPT),
        )

    def _run(
        self,
        kind: NetworkCheckKind,
        target: str,
        script_template: str,
    ) -> NetworkCheckResult:
        started = self._clock()
        try:
            result = self._runner.run(
                _powershell_arguments(
                    self._powershell_executable,
                    script_template,
                    target,
                ),
                timeout_seconds=self._timeout_seconds,
            )
        except CollectionError as exc:
            return self._result(
                kind,
                target,
                NetworkCheckStatus.ERROR,
                f"Network check could not run: {exc}",
                started,
            )

        status, message = _interpret_result(kind, result)
        return self._result(kind, target, status, message, started)

    def _result(
        self,
        kind: NetworkCheckKind,
        target: str,
        status: NetworkCheckStatus,
        message: str,
        started: float,
    ) -> NetworkCheckResult:
        duration_ms = max(0.0, (self._clock() - started) * 1000)
        return NetworkCheckResult(
            kind=kind,
            status=status,
            target=target,
            duration_ms=round(duration_ms, 3),
            message=message,
        )


def get_default_network_checker(platform_name: str | None = None) -> NetworkChecker:
    """Return live Windows checks or an offline deterministic implementation."""
    effective_platform = platform_name if platform_name is not None else platform.system()
    if effective_platform.casefold() == "windows":
        return PowerShellNetworkChecker(
            SubprocessCommandRunner(),
            find_powershell_executable(),
        )
    return MockNetworkChecker()


def _powershell_arguments(executable: str, template: str, target: str) -> tuple[str, ...]:
    script = template.replace("__TARGET__", target.replace("'", "''"))
    encoded_script = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    return (
        executable,
        "-NoLogo",
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-EncodedCommand",
        encoded_script,
    )


def _interpret_result(
    kind: NetworkCheckKind,
    result: CommandResult,
) -> tuple[NetworkCheckStatus, str]:
    if result.returncode != 0:
        return NetworkCheckStatus.ERROR, "Network check process returned an error."
    if result.stderr.strip():
        return NetworkCheckStatus.ERROR, "Network check process produced error output."
    output = result.stdout.strip().casefold()
    if output == "true":
        if kind is NetworkCheckKind.GATEWAY_REACHABILITY:
            return NetworkCheckStatus.PASSED, "Gateway reachability check succeeded."
        return NetworkCheckStatus.PASSED, "DNS resolution check succeeded."
    if output == "false":
        if kind is NetworkCheckKind.GATEWAY_REACHABILITY:
            return NetworkCheckStatus.FAILED, "Gateway reachability check failed."
        return NetworkCheckStatus.FAILED, "DNS resolution check failed."
    return NetworkCheckStatus.ERROR, "Network check process returned an unexpected result."


def _skipped_results() -> tuple[NetworkCheckResult, ...]:
    message = "Check skipped because no active IPv4 network path is available."
    return (
        NetworkCheckResult(
            kind=NetworkCheckKind.GATEWAY_REACHABILITY,
            status=NetworkCheckStatus.SKIPPED,
            duration_ms=0.0,
            message=message,
        ),
        NetworkCheckResult(
            kind=NetworkCheckKind.DNS_RESOLUTION,
            status=NetworkCheckStatus.SKIPPED,
            target=DNS_PROBE_HOSTNAME,
            duration_ms=0.0,
            message=message,
        ),
    )
