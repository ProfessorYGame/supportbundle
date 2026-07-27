"""Windows collector backed by CIM and modern PowerShell cmdlets."""

from __future__ import annotations

import json
import shutil
from collections.abc import Mapping, Sequence
from datetime import datetime
from ipaddress import IPv4Address, IPv6Address, ip_address
from typing import Any

from supportbundle.collectors.commands import CommandRunner, SubprocessCommandRunner
from supportbundle.exceptions import CollectionError
from supportbundle.models import (
    AddressFamily,
    CollectedData,
    CollectionSource,
    DiskInfo,
    DnsServerInfo,
    GatewayInfo,
    IPAddressInfo,
    MemoryInfo,
    NetworkAdapterInfo,
    VolumePurpose,
    WindowsInfo,
)
from supportbundle.network import DefaultRouteInfo, select_active_network_path

DEFAULT_TIMEOUT_SECONDS = 30.0

POWERSHELL_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
Set-StrictMode -Version Latest
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)

$os = Get-CimInstance -ClassName Win32_OperatingSystem
$computer = Get-CimInstance -ClassName Win32_ComputerSystem

$totalBytes = [long]$computer.TotalPhysicalMemory
$availableBytes = [long]$os.FreePhysicalMemory * 1KB
$systemDriveLetter = ([string]$env:SystemDrive).TrimEnd(':')
$partitions = @(Get-Partition)

$volumes = @(
    Get-Volume | Where-Object { $_.DriveType -eq 'Fixed' } | ForEach-Object {
        $volume = $_
        $driveLetterValue = if ($null -eq $volume.DriveLetter) {
            $null
        } else {
            [string]$volume.DriveLetter
        }
        $driveLetter = if ([string]::IsNullOrWhiteSpace($driveLetterValue)) {
            $null
        } else {
            "$driveLetterValue`:"
        }
        $partition = if ($null -ne $driveLetterValue) {
            $partitions |
                Where-Object { [string]$_.DriveLetter -eq $driveLetterValue } |
                Select-Object -First 1
        } elseif (-not [string]::IsNullOrWhiteSpace($volume.Path)) {
            $volumePath = [string]$volume.Path
            $partitions |
                Where-Object { @($_.AccessPaths) -contains $volumePath } |
                Select-Object -First 1
        } else {
            $null
        }

        $mountPoints = @()
        if ($null -ne $partition) {
            foreach ($accessPath in @($partition.AccessPaths)) {
                if (
                    -not [string]::IsNullOrWhiteSpace($accessPath) -and
                    $accessPath -notmatch '^\\\\\?\\Volume\{'
                ) {
                    $mountPoints += [string]$accessPath
                }
            }
        }

        $isSystemVolume = (
            $null -ne $driveLetterValue -and
            $driveLetterValue.Equals($systemDriveLetter, [StringComparison]::OrdinalIgnoreCase)
        )
        $isHidden = $null -ne $partition -and [bool]$partition.IsHidden
        $partitionType = if ($null -eq $partition) { '' } else { [string]$partition.Type }
        $gptType = if ($null -eq $partition) { '' } else { [string]$partition.GptType }
        $isEfi = (
            $partitionType.Equals('System', [StringComparison]::OrdinalIgnoreCase) -or
            $gptType.Equals(
                '{c12a7328-f81f-11d2-ba4b-00a0c93ec93b}',
                [StringComparison]::OrdinalIgnoreCase
            )
        )
        $isRecovery = (
            $partitionType.Equals('Recovery', [StringComparison]::OrdinalIgnoreCase) -or
            $gptType.Equals(
                '{de94bba4-06d1-4d40-a16a-bfd50179d6ac}',
                [StringComparison]::OrdinalIgnoreCase
            )
        )
        $purpose = if ($isEfi) {
            'efi'
        } elseif ($isRecovery) {
            'recovery'
        } elseif ($isSystemVolume) {
            'system'
        } elseif ($null -ne $driveLetter) {
            'data'
        } elseif ($null -eq $partition) {
            'unknown'
        } elseif ($mountPoints.Count -gt 0) {
            'data'
        } elseif ($isHidden -or [long]$volume.Size -lt 2GB) {
            'service'
        } else {
            'unknown'
        }
        $volumeName = if ($null -ne $driveLetter) {
            $driveLetter
        } elseif (-not [string]::IsNullOrWhiteSpace($volume.Path)) {
            [string]$volume.Path
        } elseif (-not [string]::IsNullOrWhiteSpace($volume.UniqueId)) {
            [string]$volume.UniqueId
        } else {
            'Unidentified volume'
        }

        [PSCustomObject]@{
            name = [string]$volumeName
            drive_letter = $driveLetter
            mount_points = @($mountPoints)
            filesystem = if ($null -eq $volume.FileSystem) {
                $null
            } else {
                [string]$volume.FileSystem
            }
            label = if ([string]::IsNullOrWhiteSpace($volume.FileSystemLabel)) {
                $null
            } else {
                [string]$volume.FileSystemLabel
            }
            total_bytes = [long]$volume.Size
            free_bytes = [long]$volume.SizeRemaining
            health_status = [string]$volume.HealthStatus
            operational_status = [string]($volume.OperationalStatus -join ', ')
            purpose = $purpose
            is_system_volume = [bool]$isSystemVolume
            is_hidden = [bool]$isHidden
        }
    }
)

$configurations = @(Get-NetIPConfiguration -All)
$dnsConfigurations = @(Get-DnsClientServerAddress)
$ipv4Interfaces = @(Get-NetIPInterface -AddressFamily IPv4)
$adapters = @(
    Get-NetAdapter -IncludeHidden | ForEach-Object {
        $adapter = $_
        $configuration = $configurations |
            Where-Object { $_.InterfaceIndex -eq $adapter.InterfaceIndex } |
            Select-Object -First 1
        $ipAddresses = @()
        $dnsServers = @()
        $gateways = @()

        if ($null -ne $configuration) {
            foreach ($item in @($configuration.IPv4Address)) {
                if ($null -ne $item) {
                    $ipAddresses += [PSCustomObject]@{
                        address = [string]$item.IPAddress
                        address_family = 'IPv4'
                        prefix_length = [int]$item.PrefixLength
                    }
                }
            }
            foreach ($item in @($configuration.IPv6Address)) {
                if ($null -ne $item) {
                    $ipAddresses += [PSCustomObject]@{
                        address = [string]$item.IPAddress
                        address_family = 'IPv6'
                        prefix_length = [int]$item.PrefixLength
                    }
                }
            }
            foreach ($dnsConfiguration in @(
                $dnsConfigurations |
                    Where-Object { $_.InterfaceIndex -eq $adapter.InterfaceIndex }
            )) {
                foreach ($server in @($dnsConfiguration.ServerAddresses)) {
                    if (-not [string]::IsNullOrWhiteSpace($server)) {
                        $dnsServers += [PSCustomObject]@{
                            address = [string]$server
                            address_family = if ($server -match ':') { 'IPv6' } else { 'IPv4' }
                        }
                    }
                }
            }
            foreach ($gateway in @($configuration.IPv4DefaultGateway)) {
                if ($null -ne $gateway) {
                    $gateways += [PSCustomObject]@{
                        address = [string]$gateway.NextHop
                        address_family = 'IPv4'
                    }
                }
            }
            foreach ($gateway in @($configuration.IPv6DefaultGateway)) {
                if ($null -ne $gateway) {
                    $gateways += [PSCustomObject]@{
                        address = [string]$gateway.NextHop
                        address_family = 'IPv6'
                    }
                }
            }
        }

        [PSCustomObject]@{
            name = if ([string]::IsNullOrWhiteSpace($adapter.InterfaceDescription)) {
                if ([string]::IsNullOrWhiteSpace($adapter.Name)) {
                    "Interface $($adapter.InterfaceIndex)"
                } else {
                    [string]$adapter.Name
                }
            } else {
                [string]$adapter.InterfaceDescription
            }
            interface_alias = if ([string]::IsNullOrWhiteSpace($adapter.Name)) {
                "Interface $($adapter.InterfaceIndex)"
            } else {
                [string]$adapter.Name
            }
            interface_index = [int]$adapter.InterfaceIndex
            status = [string]$adapter.Status
            mac_address = if ([string]::IsNullOrWhiteSpace($adapter.MacAddress)) {
                $null
            } else {
                [string]$adapter.MacAddress
            }
            link_speed_bps = if ($null -eq $adapter.ReceiveLinkSpeed) {
                $null
            } else {
                [long]$adapter.ReceiveLinkSpeed
            }
            ip_addresses = @($ipAddresses)
            dns_servers = @($dnsServers)
            gateways = @($gateways)
        }
    }
)

$defaultRoutes = @(
    foreach ($route in @(
        Get-NetRoute `
            -AddressFamily IPv4 `
            -DestinationPrefix '0.0.0.0/0' `
            -PolicyStore ActiveStore
    )) {
        if ([string]$route.State -ne 'Alive') {
            continue
        }
        $gateway = [string]$route.NextHop
        if ([string]::IsNullOrWhiteSpace($gateway) -or $gateway -eq '0.0.0.0') {
            continue
        }
        $ipInterface = $ipv4Interfaces |
            Where-Object { $_.InterfaceIndex -eq $route.InterfaceIndex } |
            Select-Object -First 1
        if ($null -eq $ipInterface) {
            continue
        }
        [PSCustomObject]@{
            interface_index = [int]$route.InterfaceIndex
            gateway = $gateway
            route_metric = [int]$route.RouteMetric
            interface_metric = [int]$ipInterface.InterfaceMetric
        }
    }
)

[PSCustomObject]@{
    windows = [PSCustomObject]@{
        product_name = [string]$os.Caption
        version = [string]$os.Version
        build_number = [string]$os.BuildNumber
        architecture = [string]$os.OSArchitecture
        computer_name = [string]$computer.Name
        last_boot_time = $os.LastBootUpTime.ToString('o')
    }
    memory = [PSCustomObject]@{
        total_bytes = $totalBytes
        available_bytes = $availableBytes
        used_bytes = $totalBytes - $availableBytes
        usage_percent = (($totalBytes - $availableBytes) / $totalBytes) * 100
    }
    disks = @($volumes)
    network_adapters = @($adapters)
    default_routes = @($defaultRoutes)
} | ConvertTo-Json -Depth 8 -Compress
""".strip()


class WindowsCollector:
    """Collect a validated Windows snapshot through one bounded PowerShell call."""

    def __init__(
        self,
        runner: CommandRunner,
        powershell_executable: str,
        *,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        self._runner = runner
        self._powershell_executable = powershell_executable
        self._timeout_seconds = timeout_seconds

    @property
    def source(self) -> CollectionSource:
        return CollectionSource.WINDOWS

    def collect(self) -> CollectedData:
        args = (
            self._powershell_executable,
            "-NoLogo",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            POWERSHELL_SCRIPT,
        )
        result = self._runner.run(args, timeout_seconds=self._timeout_seconds)
        if result.returncode != 0:
            detail = result.stderr.strip() or "PowerShell returned no error details"
            raise CollectionError(f"PowerShell collection failed: {detail}")
        if result.stderr.strip():
            raise CollectionError(
                f"PowerShell collection produced error output: {result.stderr.strip()}"
            )
        if not result.stdout.strip():
            raise CollectionError("PowerShell collection returned no data")

        try:
            raw = json.loads(result.stdout)
            return parse_collected_data(raw)
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            raise CollectionError(f"PowerShell returned invalid diagnostic data: {exc}") from exc


def create_windows_collector() -> WindowsCollector:
    """Create a Windows collector using an installed PowerShell executable."""
    return WindowsCollector(SubprocessCommandRunner(), find_powershell_executable())


def find_powershell_executable() -> str:
    """Return the preferred installed PowerShell executable."""
    executable = (
        shutil.which("pwsh.exe")
        or shutil.which("powershell.exe")
        or shutil.which("pwsh")
        or shutil.which("powershell")
    )
    if executable is None:
        raise CollectionError("PowerShell was not found on PATH")
    return executable


def parse_collected_data(value: Any) -> CollectedData:
    """Convert decoded PowerShell JSON into strict domain models."""
    root = _mapping(value, "root")
    windows = _mapping(_required(root, "windows"), "windows")
    memory = _mapping(_required(root, "memory"), "memory")

    total_bytes = _integer(_required(memory, "total_bytes"), "memory.total_bytes")
    available_bytes = _integer(_required(memory, "available_bytes"), "memory.available_bytes")
    disks = tuple(
        _parse_disk(item, index)
        for index, item in enumerate(_list(_required(root, "disks"), "disks"))
    )
    adapters = tuple(
        _parse_adapter(item, index)
        for index, item in enumerate(_list(_required(root, "network_adapters"), "network_adapters"))
    )
    routes = tuple(
        _parse_default_route(item, index)
        for index, item in enumerate(_list(_required(root, "default_routes"), "default_routes"))
    )

    return CollectedData(
        windows=WindowsInfo(
            product_name=_string(_required(windows, "product_name"), "windows.product_name"),
            version=_string(_required(windows, "version"), "windows.version"),
            build_number=_string(_required(windows, "build_number"), "windows.build_number"),
            architecture=_string(_required(windows, "architecture"), "windows.architecture"),
            computer_name=_string(_required(windows, "computer_name"), "windows.computer_name"),
            last_boot_time=_datetime(
                _required(windows, "last_boot_time"), "windows.last_boot_time"
            ),
        ),
        memory=MemoryInfo(
            total_bytes=total_bytes,
            available_bytes=available_bytes,
            used_bytes=_integer(_required(memory, "used_bytes"), "memory.used_bytes"),
            usage_percent=_number(_required(memory, "usage_percent"), "memory.usage_percent"),
        ),
        disks=disks,
        network_adapters=adapters,
        active_network_path=select_active_network_path(adapters, routes),
    )


def _parse_disk(value: Any, index: int) -> DiskInfo:
    name = f"disks[{index}]"
    item = _mapping(value, name)
    return DiskInfo(
        name=_string(_required(item, "name"), f"{name}.name"),
        drive_letter=_optional_string(item.get("drive_letter"), f"{name}.drive_letter"),
        mount_points=tuple(
            _string(path, f"{name}.mount_points[{path_index}]")
            for path_index, path in enumerate(
                _list(_required(item, "mount_points"), f"{name}.mount_points")
            )
        ),
        filesystem=_optional_string(item.get("filesystem"), f"{name}.filesystem"),
        label=_optional_string(item.get("label"), f"{name}.label"),
        total_bytes=_integer(_required(item, "total_bytes"), f"{name}.total_bytes"),
        free_bytes=_integer(_required(item, "free_bytes"), f"{name}.free_bytes"),
        health_status=_string(_required(item, "health_status"), f"{name}.health_status"),
        operational_status=_string(
            _required(item, "operational_status"), f"{name}.operational_status"
        ),
        purpose=_purpose(_required(item, "purpose"), f"{name}.purpose"),
        is_system_volume=_boolean(_required(item, "is_system_volume"), f"{name}.is_system_volume"),
        is_hidden=_boolean(_required(item, "is_hidden"), f"{name}.is_hidden"),
    )


def _parse_adapter(value: Any, index: int) -> NetworkAdapterInfo:
    name = f"network_adapters[{index}]"
    item = _mapping(value, name)
    return NetworkAdapterInfo(
        name=_string(_required(item, "name"), f"{name}.name"),
        interface_alias=_string(_required(item, "interface_alias"), f"{name}.interface_alias"),
        interface_index=_integer(_required(item, "interface_index"), f"{name}.interface_index"),
        status=_string(_required(item, "status"), f"{name}.status"),
        mac_address=_optional_string(item.get("mac_address"), f"{name}.mac_address"),
        link_speed_bps=_optional_integer(item.get("link_speed_bps"), f"{name}.link_speed_bps"),
        ip_addresses=tuple(
            _parse_ip(item_value, name, item_index)
            for item_index, item_value in enumerate(
                _list(_required(item, "ip_addresses"), f"{name}.ip_addresses")
            )
        ),
        dns_servers=tuple(
            _parse_dns(item_value, name, item_index)
            for item_index, item_value in enumerate(
                _list(_required(item, "dns_servers"), f"{name}.dns_servers")
            )
        ),
        gateways=tuple(
            _parse_gateway(item_value, name, item_index)
            for item_index, item_value in enumerate(
                _list(_required(item, "gateways"), f"{name}.gateways")
            )
        ),
    )


def _parse_default_route(value: Any, index: int) -> DefaultRouteInfo:
    name = f"default_routes[{index}]"
    item = _mapping(value, name)
    gateway = _ip(_required(item, "gateway"), f"{name}.gateway")
    if not isinstance(gateway, IPv4Address):
        raise ValueError(f"{name}.gateway must be an IPv4 address")
    return DefaultRouteInfo(
        interface_index=_integer(_required(item, "interface_index"), f"{name}.interface_index"),
        gateway=gateway,
        route_metric=_integer(_required(item, "route_metric"), f"{name}.route_metric"),
        interface_metric=_integer(_required(item, "interface_metric"), f"{name}.interface_metric"),
    )


def _parse_ip(value: Any, adapter_name: str, index: int) -> IPAddressInfo:
    name = f"{adapter_name}.ip_addresses[{index}]"
    item = _mapping(value, name)
    return IPAddressInfo(
        address=_ip(_required(item, "address"), f"{name}.address"),
        address_family=_family(_required(item, "address_family"), f"{name}.address_family"),
        prefix_length=_integer(_required(item, "prefix_length"), f"{name}.prefix_length"),
    )


def _parse_dns(value: Any, adapter_name: str, index: int) -> DnsServerInfo:
    name = f"{adapter_name}.dns_servers[{index}]"
    item = _mapping(value, name)
    return DnsServerInfo(
        address=_ip(_required(item, "address"), f"{name}.address"),
        address_family=_family(_required(item, "address_family"), f"{name}.address_family"),
    )


def _parse_gateway(value: Any, adapter_name: str, index: int) -> GatewayInfo:
    name = f"{adapter_name}.gateways[{index}]"
    item = _mapping(value, name)
    return GatewayInfo(
        address=_ip(_required(item, "address"), f"{name}.address"),
        address_family=_family(_required(item, "address_family"), f"{name}.address_family"),
    )


def _mapping(value: Any, name: str) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise TypeError(f"{name} must be an object")
    return value


def _list(value: Any, name: str) -> Sequence[Any]:
    if not isinstance(value, list):
        raise TypeError(f"{name} must be an array")
    return value


def _required(value: Mapping[str, Any], key: str) -> Any:
    if key not in value:
        raise ValueError(f"missing required field {key!r}")
    return value[key]


def _string(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise TypeError(f"{name} must be a non-empty string")
    return value


def _optional_string(value: Any, name: str) -> str | None:
    if value is None:
        return None
    return _string(value, name)


def _integer(value: Any, name: str) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be an integer")
    return value


def _optional_integer(value: Any, name: str) -> int | None:
    if value is None:
        return None
    return _integer(value, name)


def _number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a number")
    return float(value)


def _boolean(value: Any, name: str) -> bool:
    if type(value) is not bool:
        raise TypeError(f"{name} must be a boolean")
    return value


def _datetime(value: Any, name: str) -> datetime:
    text = _string(value, name)
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{name} must be an ISO 8601 datetime") from exc


def _ip(value: Any, name: str) -> IPv4Address | IPv6Address:
    text = _string(value, name)
    try:
        return ip_address(text)
    except ValueError as exc:
        raise ValueError(f"{name} must be an IPv4 or IPv6 address") from exc


def _family(value: Any, name: str) -> AddressFamily:
    text = _string(value, name)
    try:
        return AddressFamily(text)
    except ValueError as exc:
        raise ValueError(f"{name} must be IPv4 or IPv6") from exc


def _purpose(value: Any, name: str) -> VolumePurpose:
    text = _string(value, name)
    try:
        return VolumePurpose(text)
    except ValueError as exc:
        raise ValueError(f"{name} has an unsupported volume purpose") from exc
