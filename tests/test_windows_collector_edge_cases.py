"""Edge-case tests for Windows collection and executable selection."""

from __future__ import annotations

import ipaddress
import json
from collections.abc import Sequence
from importlib.resources import files
from typing import Any

import pytest

from supportbundle.collectors.commands import CommandResult
from supportbundle.collectors.windows import (
    POWERSHELL_SCRIPT,
    WindowsCollector,
    create_windows_collector,
)
from supportbundle.exceptions import CollectionError


class StaticRunner:
    def __init__(self, result: CommandResult) -> None:
        self.result = result

    def run(self, args: Sequence[str], *, timeout_seconds: float) -> CommandResult:
        del args, timeout_seconds
        return self.result


def _mock_payload() -> dict[str, Any]:
    content = files("supportbundle.data").joinpath("mock_snapshot.json").read_text("utf-8")
    value: dict[str, Any] = json.loads(content)
    return value


def test_empty_stdout_is_rejected() -> None:
    runner = StaticRunner(CommandResult(("powershell.exe",), 0, " \r\n", ""))

    with pytest.raises(CollectionError, match="returned no data"):
        WindowsCollector(runner, "powershell.exe").collect()


def test_stderr_with_zero_exit_code_is_not_silently_ignored() -> None:
    runner = StaticRunner(
        CommandResult(("powershell.exe",), 0, json.dumps(_mock_payload()), "error")
    )

    with pytest.raises(CollectionError, match="error output"):
        WindowsCollector(runner, "powershell.exe").collect()


def test_partial_cim_failure_is_reported_instead_of_writing_partial_data() -> None:
    runner = StaticRunner(
        CommandResult(
            ("powershell.exe",),
            1,
            json.dumps(_mock_payload()),
            "Get-CimInstance: Invalid class Win32_ComputerSystem",
        )
    )

    with pytest.raises(CollectionError, match="Invalid class"):
        WindowsCollector(runner, "powershell.exe").collect()


def test_disconnected_adapter_without_dns_gateway_or_addresses_is_valid() -> None:
    payload = _mock_payload()
    adapter = payload["network_adapters"][0]
    adapter["status"] = "Disconnected"
    adapter["ip_addresses"] = []
    adapter["dns_servers"] = []
    adapter["gateways"] = []
    runner = StaticRunner(CommandResult(("powershell.exe",), 0, json.dumps(payload), ""))

    data = WindowsCollector(runner, "powershell.exe").collect()

    assert data.network_adapters[0].status == "Disconnected"
    assert data.network_adapters[0].ip_addresses == ()
    assert data.network_adapters[0].dns_servers == ()
    assert data.network_adapters[0].gateways == ()


def test_ipv4_and_ipv6_are_preserved() -> None:
    runner = StaticRunner(CommandResult(("powershell.exe",), 0, json.dumps(_mock_payload()), ""))

    addresses = (
        WindowsCollector(runner, "powershell.exe").collect().network_adapters[0].ip_addresses
    )

    versions = [ipaddress.ip_address(str(address.address)).version for address in addresses]

    assert versions == [4, 6]


def test_powershell_7_is_preferred(monkeypatch: pytest.MonkeyPatch) -> None:
    paths = {
        "pwsh.exe": r"C:\Program Files\PowerShell\7\pwsh.exe",
        "powershell.exe": r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
    }
    monkeypatch.setattr("supportbundle.collectors.windows.shutil.which", paths.get)

    collector = create_windows_collector()

    assert collector._powershell_executable == paths["pwsh.exe"]


def test_windows_powershell_is_used_when_pwsh_is_absent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    windows_powershell = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
    paths = {"powershell.exe": windows_powershell}
    monkeypatch.setattr("supportbundle.collectors.windows.shutil.which", paths.get)

    collector = create_windows_collector()

    assert collector._powershell_executable == windows_powershell


def test_missing_powershell_is_an_expected_collection_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("supportbundle.collectors.windows.shutil.which", lambda _: None)

    with pytest.raises(CollectionError, match="not found"):
        create_windows_collector()


def test_powershell_payload_stops_on_partial_cmdlet_failures() -> None:
    assert "$ErrorActionPreference = 'Stop'" in POWERSHELL_SCRIPT
    assert "Get-CimInstance -ClassName Win32_OperatingSystem" in POWERSHELL_SCRIPT
    assert "Get-CimInstance -ClassName Win32_ComputerSystem" in POWERSHELL_SCRIPT
