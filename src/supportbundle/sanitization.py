"""Deterministic in-report sanitization of host identifiers."""

from __future__ import annotations

import re
from collections import defaultdict
from ipaddress import IPv4Address, IPv6Address

from supportbundle.models import (
    ActiveNetworkPath,
    CollectedData,
    DiagnosticFinding,
    DiskInfo,
    DnsServerInfo,
    GatewayInfo,
    IPAddressInfo,
    NetworkAdapterInfo,
    NetworkCheckResult,
    SupportBundleReport,
    WindowsInfo,
)

VOLUME_GUID_PATTERN = re.compile(r"\\\\\?\\Volume\{[0-9A-Fa-f-]+\}\\?")
DRIVE_ROOT_PATTERN = re.compile(r"^[A-Za-z]:\\?$")


def sanitize_report(report: SupportBundleReport) -> SupportBundleReport:
    """Mask stable host identifiers while preserving report relationships."""
    if report.sanitized:
        return report
    sanitizer = _Sanitizer()
    data = sanitizer.data(report.data)
    diagnostics = tuple(sanitizer.finding(item) for item in report.diagnostics)
    return SupportBundleReport(
        schema_version=report.schema_version,
        tool_version=report.tool_version,
        collected_at=report.collected_at,
        source=report.source,
        profile=report.profile,
        sanitized=True,
        data=data,
        diagnostics=diagnostics,
        network_checks=tuple(sanitizer.network_check(item) for item in report.network_checks),
    )


class _Sanitizer:
    def __init__(self) -> None:
        self._tokens: dict[tuple[str, str], str] = {}
        self._counts: defaultdict[str, int] = defaultdict(int)
        self._replacements: dict[str, str] = {}

    def data(self, data: CollectedData) -> CollectedData:
        computer_name = self._token("computer", "COMPUTER", data.windows.computer_name)
        windows = WindowsInfo(
            product_name=data.windows.product_name,
            version=data.windows.version,
            build_number=data.windows.build_number,
            architecture=data.windows.architecture,
            computer_name=computer_name,
            last_boot_time=data.windows.last_boot_time,
        )
        disks = tuple(self._disk(disk) for disk in data.disks)
        adapters = tuple(self._adapter(adapter) for adapter in data.network_adapters)
        active_network_path = (
            None
            if data.active_network_path is None
            else self._active_path(data.active_network_path)
        )
        return CollectedData(
            windows=windows,
            memory=data.memory,
            disks=disks,
            network_adapters=adapters,
            active_network_path=active_network_path,
        )

    def finding(self, finding: DiagnosticFinding) -> DiagnosticFinding:
        return DiagnosticFinding(
            code=finding.code,
            severity=finding.severity,
            message=self._text(finding.message),
            recommendation=self._text(finding.recommendation),
        )

    def network_check(self, check: NetworkCheckResult) -> NetworkCheckResult:
        return NetworkCheckResult(
            kind=check.kind,
            status=check.status,
            target=None if check.target is None else self._text(check.target),
            duration_ms=check.duration_ms,
            message=self._text(check.message),
        )

    def _disk(self, disk: DiskInfo) -> DiskInfo:
        return DiskInfo(
            name=self._volume_text(disk.name),
            drive_letter=disk.drive_letter,
            mount_points=tuple(self._mount_point(path) for path in disk.mount_points),
            filesystem=disk.filesystem,
            label=(
                None
                if disk.label is None
                else self._token("volume-label", "VOLUME-LABEL", disk.label)
            ),
            total_bytes=disk.total_bytes,
            free_bytes=disk.free_bytes,
            health_status=disk.health_status,
            operational_status=disk.operational_status,
            purpose=disk.purpose,
            is_system_volume=disk.is_system_volume,
            is_hidden=disk.is_hidden,
        )

    def _adapter(self, adapter: NetworkAdapterInfo) -> NetworkAdapterInfo:
        return NetworkAdapterInfo(
            name=adapter.name,
            interface_alias=adapter.interface_alias,
            interface_index=adapter.interface_index,
            status=adapter.status,
            mac_address=(
                None
                if adapter.mac_address is None
                else self._token("mac", "MAC", adapter.mac_address)
            ),
            link_speed_bps=adapter.link_speed_bps,
            ip_addresses=tuple(self._ip_address(item) for item in adapter.ip_addresses),
            dns_servers=tuple(self._dns(item) for item in adapter.dns_servers),
            gateways=tuple(self._gateway(item) for item in adapter.gateways),
        )

    def _active_path(self, path: ActiveNetworkPath) -> ActiveNetworkPath:
        return ActiveNetworkPath(
            interface_index=path.interface_index,
            interface_alias=path.interface_alias,
            gateway=self._ipv4(path.gateway),
            dns_servers=tuple(self._dns(item) for item in path.dns_servers),
            route_metric=path.route_metric,
            interface_metric=path.interface_metric,
        )

    def _ip_address(self, item: IPAddressInfo) -> IPAddressInfo:
        return IPAddressInfo(
            address=self._ip(item.address),
            address_family=item.address_family,
            prefix_length=item.prefix_length,
        )

    def _dns(self, item: DnsServerInfo) -> DnsServerInfo:
        return DnsServerInfo(
            address=self._ip(item.address),
            address_family=item.address_family,
        )

    def _gateway(self, item: GatewayInfo) -> GatewayInfo:
        return GatewayInfo(
            address=self._ip(item.address),
            address_family=item.address_family,
        )

    def _ip(self, address: IPv4Address | IPv6Address | str) -> IPv4Address | IPv6Address | str:
        if isinstance(address, str):
            return address
        if address.is_loopback:
            return address
        return self._token("ip", "PRIVATE-IP", str(address))

    def _ipv4(self, address: IPv4Address | str) -> IPv4Address | str:
        if isinstance(address, str) or address.is_loopback:
            return address
        return self._token("ip", "PRIVATE-IP", str(address))

    def _volume_text(self, value: str) -> str:
        def replace(match: re.Match[str]) -> str:
            original = match.group(0)
            canonical = original.rstrip("\\").casefold()
            return self._token("volume", "VOLUME", canonical, original=original)

        return VOLUME_GUID_PATTERN.sub(replace, value)

    def _mount_point(self, value: str) -> str:
        sanitized = self._volume_text(value)
        if sanitized != value or DRIVE_ROOT_PATTERN.fullmatch(value):
            return sanitized
        return self._token("path", "PATH", value)

    def _token(self, category: str, prefix: str, value: str, *, original: str | None = None) -> str:
        key = (category, value.casefold())
        token = self._tokens.get(key)
        if token is None:
            self._counts[category] += 1
            token = f"{prefix}-{self._counts[category]:02d}"
            self._tokens[key] = token
        self._replacements[original if original is not None else value] = token
        return token

    def _text(self, value: str) -> str:
        result = value
        for original, replacement in sorted(
            self._replacements.items(), key=lambda item: len(item[0]), reverse=True
        ):
            result = result.replace(original, replacement)
        return result
