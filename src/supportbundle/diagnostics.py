"""Deterministic, read-only diagnostic rules."""

from __future__ import annotations

from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Network

from supportbundle.models import (
    CollectedData,
    DiagnosticFinding,
    DiagnosticSeverity,
    DiskInfo,
    NetworkCheckKind,
    NetworkCheckResult,
    NetworkCheckStatus,
    VolumePurpose,
)

GIBIBYTE = 1024**3
MIN_ANALYZED_VOLUME_BYTES = 2 * GIBIBYTE
APIPA_NETWORK = IPv4Network("169.254.0.0/16")


@dataclass(frozen=True, slots=True)
class DiagnosticCounts:
    """Counts rendered by the doctor command."""

    critical: int
    warnings: int
    passed: int

    @property
    def status(self) -> str:
        if self.critical:
            return "CRITICAL"
        if self.warnings:
            return "WARNING"
        return "OK"


def analyze(
    data: CollectedData,
    *,
    minimum_volume_bytes: int = MIN_ANALYZED_VOLUME_BYTES,
) -> tuple[DiagnosticFinding, ...]:
    """Return common support findings without changing the operating system."""
    findings: list[DiagnosticFinding] = []

    available_ratio = data.memory.available_bytes / data.memory.total_bytes
    if available_ratio < 0.05:
        findings.append(
            _finding(
                "MEMORY_CRITICALLY_LOW",
                DiagnosticSeverity.CRITICAL,
                "Available physical memory is below 5%.",
                "Close memory-intensive applications or investigate sustained memory usage.",
            )
        )
    elif available_ratio < 0.10 or data.memory.available_bytes < GIBIBYTE:
        findings.append(
            _finding(
                "MEMORY_LOW",
                DiagnosticSeverity.WARNING,
                "Available physical memory is low.",
                "Review the largest memory consumers and recent workload changes.",
            )
        )

    for disk in data.disks:
        if should_analyze_disk_space(disk, minimum_volume_bytes=minimum_volume_bytes):
            free_ratio = disk.free_bytes / disk.total_bytes
            if free_ratio < 0.05:
                findings.append(
                    _finding(
                        "DISK_SPACE_CRITICALLY_LOW",
                        DiagnosticSeverity.CRITICAL,
                        f"Volume {disk.name} has less than 5% free space.",
                        "Review large files and approved cleanup procedures for this volume.",
                    )
                )
            elif free_ratio < 0.10:
                findings.append(
                    _finding(
                        "DISK_SPACE_LOW",
                        DiagnosticSeverity.WARNING,
                        f"Volume {disk.name} has less than 10% free space.",
                        "Plan capacity remediation before the volume becomes full.",
                    )
                )
        if disk.health_status.casefold() != "healthy":
            findings.append(
                _finding(
                    "DISK_HEALTH_NOT_HEALTHY",
                    DiagnosticSeverity.CRITICAL,
                    f"Volume {disk.name} reports health status {disk.health_status!r}.",
                    "Escalate for storage diagnostics and protect important data.",
                )
            )

    active_adapters = [
        adapter for adapter in data.network_adapters if adapter.status.casefold() == "up"
    ]
    if not active_adapters:
        findings.append(
            _finding(
                "NO_ACTIVE_NETWORK_ADAPTER",
                DiagnosticSeverity.CRITICAL,
                "No network adapter reports an Up state.",
                "Check cabling, Wi-Fi state, and the expected adapter in Windows Settings.",
            )
        )
    else:
        dns_servers = (
            data.active_network_path.dns_servers
            if data.active_network_path is not None
            else tuple(server for adapter in active_adapters for server in adapter.dns_servers)
        )
        if not dns_servers:
            findings.append(
                _finding(
                    "DNS_NOT_CONFIGURED",
                    DiagnosticSeverity.WARNING,
                    "No DNS servers are configured on the active network path.",
                    "Verify the approved DHCP or static DNS configuration.",
                )
            )
        if data.active_network_path is None:
            findings.append(
                _finding(
                    "DEFAULT_GATEWAY_MISSING",
                    DiagnosticSeverity.WARNING,
                    "No usable active IPv4 default route is configured.",
                    "Verify the approved DHCP or static gateway configuration.",
                )
            )

    if any(
        isinstance(ip.address, IPv4Address) and ip.address in APIPA_NETWORK
        for adapter in active_adapters
        for ip in adapter.ip_addresses
    ):
        findings.append(
            _finding(
                "APIPA_ADDRESS_DETECTED",
                DiagnosticSeverity.WARNING,
                "An active adapter has a self-assigned 169.254.0.0/16 address.",
                "Check DHCP reachability and the adapter's expected IP configuration.",
            )
        )

    return tuple(findings)


def should_analyze_disk_space(
    disk: DiskInfo,
    *,
    minimum_volume_bytes: int = MIN_ANALYZED_VOLUME_BYTES,
) -> bool:
    """Return whether free-space rules should apply to a classified volume."""
    if minimum_volume_bytes < 0:
        raise ValueError("minimum_volume_bytes cannot be negative")
    if disk.total_bytes == 0:
        return False
    if disk.purpose in {
        VolumePurpose.EFI,
        VolumePurpose.RECOVERY,
        VolumePurpose.SERVICE,
        VolumePurpose.UNKNOWN,
    }:
        return False
    user_mount_points = tuple(
        path for path in disk.mount_points if not path.casefold().startswith("\\\\?\\volume{")
    )
    if disk.is_hidden and disk.drive_letter is None and not user_mount_points:
        return False
    if disk.is_system_volume or disk.drive_letter is not None:
        return True
    return (
        disk.filesystem is not None
        and bool(user_mount_points)
        and disk.total_bytes >= minimum_volume_bytes
    )


def analyze_network_checks(
    checks: tuple[NetworkCheckResult, ...],
) -> tuple[DiagnosticFinding, ...]:
    """Convert failed opt-in probes into actionable diagnostic findings."""
    findings: list[DiagnosticFinding] = []
    for check in checks:
        if check.status not in {NetworkCheckStatus.FAILED, NetworkCheckStatus.ERROR}:
            continue
        if check.kind is NetworkCheckKind.GATEWAY_REACHABILITY:
            findings.append(
                _finding(
                    "NETWORK_GATEWAY_UNREACHABLE",
                    DiagnosticSeverity.WARNING,
                    "The active IPv4 gateway did not respond to the reachability check.",
                    "Verify local link state, the configured gateway, and ICMP policy.",
                )
            )
        else:
            findings.append(
                _finding(
                    "NETWORK_DNS_RESOLUTION_FAILED",
                    DiagnosticSeverity.WARNING,
                    "The DNS resolution check did not complete successfully.",
                    "Verify DNS server reachability and the approved resolver configuration.",
                )
            )
    return tuple(findings)


def summarize(
    data: CollectedData,
    findings: tuple[DiagnosticFinding, ...],
    *,
    network_checks: tuple[NetworkCheckResult, ...] = (),
    minimum_volume_bytes: int = MIN_ANALYZED_VOLUME_BYTES,
) -> DiagnosticCounts:
    """Count failed and passed checks for unambiguous CLI rendering."""
    critical = sum(item.severity is DiagnosticSeverity.CRITICAL for item in findings)
    warnings = sum(item.severity is DiagnosticSeverity.WARNING for item in findings)
    evaluated = 1
    evaluated += len(data.disks)
    evaluated += sum(
        should_analyze_disk_space(disk, minimum_volume_bytes=minimum_volume_bytes)
        for disk in data.disks
    )
    active_adapters = [
        adapter for adapter in data.network_adapters if adapter.status.casefold() == "up"
    ]
    evaluated += 1
    if active_adapters:
        evaluated += 3
    evaluated += sum(check.status is not NetworkCheckStatus.SKIPPED for check in network_checks)
    return DiagnosticCounts(
        critical=critical,
        warnings=warnings,
        passed=max(0, evaluated - critical - warnings),
    )


def _finding(
    code: str,
    severity: DiagnosticSeverity,
    message: str,
    recommendation: str,
) -> DiagnosticFinding:
    return DiagnosticFinding(
        code=code,
        severity=severity,
        message=message,
        recommendation=recommendation,
    )
