"""Strict data contracts for collected diagnostics and their analysis."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from ipaddress import IPv4Address, IPv6Address
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

NonNegativeInt = Annotated[int, Field(ge=0)]
NonNegativeFloat = Annotated[float, Field(ge=0.0)]
PositiveInt = Annotated[int, Field(gt=0)]
Percentage = Annotated[float, Field(ge=0.0, le=100.0)]
SanitizedIPAddress = Annotated[str, Field(pattern=r"^PRIVATE-IP-[0-9]{2,}$")]
type IPAddressValue = IPv4Address | IPv6Address | SanitizedIPAddress


class StrictModel(BaseModel):
    """Base model that rejects coercion, unknown fields, and mutation."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class AddressFamily(StrEnum):
    """Supported Internet Protocol address families."""

    IPV4 = "IPv4"
    IPV6 = "IPv6"


class CollectionSource(StrEnum):
    """Origin of the diagnostic data."""

    WINDOWS = "windows"
    MOCK = "mock"


class CollectionProfile(StrEnum):
    """Requested breadth of diagnostic collection and checks."""

    BASIC = "basic"
    NETWORK = "network"
    FULL = "full"

    @property
    def includes_network_checks(self) -> bool:
        """Return whether active network probes are enabled."""
        return self in {CollectionProfile.NETWORK, CollectionProfile.FULL}


class ReportFormat(StrEnum):
    """Supported on-disk report export formats."""

    JSON = "json"
    HTML = "html"
    ALL = "all"


class NetworkCheckKind(StrEnum):
    """Stable identifiers for opt-in active network checks."""

    GATEWAY_REACHABILITY = "gateway_reachability"
    DNS_RESOLUTION = "dns_resolution"


class NetworkCheckStatus(StrEnum):
    """Outcome of an opt-in active network check."""

    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"
    ERROR = "error"


class DiagnosticSeverity(StrEnum):
    """Severity assigned by a diagnostic rule."""

    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"
    ERROR = "critical"


class VolumePurpose(StrEnum):
    """Best-effort classification used to scope volume diagnostics."""

    SYSTEM = "system"
    DATA = "data"
    EFI = "efi"
    RECOVERY = "recovery"
    SERVICE = "service"
    UNKNOWN = "unknown"


class WindowsInfo(StrictModel):
    """Windows operating-system and host identity information."""

    product_name: Annotated[str, Field(min_length=1)]
    version: Annotated[str, Field(min_length=1)]
    build_number: Annotated[str, Field(min_length=1)]
    architecture: Annotated[str, Field(min_length=1)]
    computer_name: Annotated[str, Field(min_length=1)]
    last_boot_time: datetime

    @model_validator(mode="after")
    def require_timezone(self) -> Self:
        if self.last_boot_time.utcoffset() is None:
            raise ValueError("last_boot_time must include a UTC offset")
        return self


class MemoryInfo(StrictModel):
    """Physical-memory utilization in bytes."""

    total_bytes: PositiveInt
    available_bytes: NonNegativeInt
    used_bytes: NonNegativeInt
    usage_percent: Percentage

    @model_validator(mode="after")
    def validate_totals(self) -> Self:
        if self.available_bytes > self.total_bytes:
            raise ValueError("available_bytes cannot exceed total_bytes")
        if self.used_bytes != self.total_bytes - self.available_bytes:
            raise ValueError("used_bytes must equal total_bytes - available_bytes")
        expected_percent = (self.used_bytes / self.total_bytes) * 100
        if abs(self.usage_percent - expected_percent) > 0.01:
            raise ValueError("usage_percent does not match the byte counts")
        return self


class DiskInfo(StrictModel):
    """A fixed Windows volume and its diagnostic classification."""

    name: Annotated[str, Field(min_length=1)]
    drive_letter: Annotated[str, Field(pattern=r"^[A-Z]:$")] | None = None
    mount_points: tuple[str, ...] = ()
    filesystem: str | None
    label: str | None
    total_bytes: NonNegativeInt
    free_bytes: NonNegativeInt
    health_status: Annotated[str, Field(min_length=1)]
    operational_status: Annotated[str, Field(min_length=1)]
    purpose: VolumePurpose = VolumePurpose.UNKNOWN
    is_system_volume: bool = False
    is_hidden: bool = False

    @model_validator(mode="after")
    def validate_capacity(self) -> Self:
        if self.free_bytes > self.total_bytes:
            raise ValueError("free_bytes cannot exceed total_bytes")
        return self


class IPAddressInfo(StrictModel):
    """An IP address assigned to a network interface."""

    address: IPAddressValue
    address_family: AddressFamily
    prefix_length: Annotated[int, Field(ge=0, le=128)]

    @model_validator(mode="after")
    def validate_family_and_prefix(self) -> Self:
        if isinstance(self.address, str):
            return self
        expected_family = (
            AddressFamily.IPV4 if isinstance(self.address, IPv4Address) else AddressFamily.IPV6
        )
        if self.address_family is not expected_family:
            raise ValueError("address_family does not match address")
        if expected_family is AddressFamily.IPV4 and self.prefix_length > 32:
            raise ValueError("an IPv4 prefix cannot exceed 32 bits")
        return self


class DnsServerInfo(StrictModel):
    """A DNS resolver configured on a network interface."""

    address: IPAddressValue
    address_family: AddressFamily

    @model_validator(mode="after")
    def validate_family(self) -> Self:
        if isinstance(self.address, str):
            return self
        expected_family = (
            AddressFamily.IPV4 if isinstance(self.address, IPv4Address) else AddressFamily.IPV6
        )
        if self.address_family is not expected_family:
            raise ValueError("address_family does not match address")
        return self


class GatewayInfo(StrictModel):
    """A default gateway configured on a network interface."""

    address: IPAddressValue
    address_family: AddressFamily

    @model_validator(mode="after")
    def validate_family(self) -> Self:
        if isinstance(self.address, str):
            return self
        expected_family = (
            AddressFamily.IPV4 if isinstance(self.address, IPv4Address) else AddressFamily.IPV6
        )
        if self.address_family is not expected_family:
            raise ValueError("address_family does not match address")
        return self


class NetworkAdapterInfo(StrictModel):
    """A Windows network adapter and its effective layer-3 configuration."""

    name: Annotated[str, Field(min_length=1)]
    interface_alias: Annotated[str, Field(min_length=1)]
    interface_index: NonNegativeInt
    status: Annotated[str, Field(min_length=1)]
    mac_address: str | None
    link_speed_bps: NonNegativeInt | None
    ip_addresses: tuple[IPAddressInfo, ...] = ()
    dns_servers: tuple[DnsServerInfo, ...] = ()
    gateways: tuple[GatewayInfo, ...] = ()


class ActiveNetworkPath(StrictModel):
    """Preferred active IPv4 path selected from the Windows routing table."""

    interface_index: NonNegativeInt
    interface_alias: Annotated[str, Field(min_length=1)]
    gateway: IPv4Address | SanitizedIPAddress
    dns_servers: tuple[DnsServerInfo, ...] = ()
    route_metric: NonNegativeInt
    interface_metric: NonNegativeInt


class CollectedData(StrictModel):
    """Complete read-only snapshot gathered from the local computer."""

    windows: WindowsInfo
    memory: MemoryInfo
    disks: tuple[DiskInfo, ...]
    network_adapters: tuple[NetworkAdapterInfo, ...]
    active_network_path: ActiveNetworkPath | None = None


class DiagnosticFinding(StrictModel):
    """A potential support issue detected by a deterministic rule."""

    code: Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]+$")]
    severity: DiagnosticSeverity
    message: Annotated[str, Field(min_length=1)]
    recommendation: Annotated[str, Field(min_length=1)]


class NetworkCheckResult(StrictModel):
    """Result and elapsed duration of one opt-in active network check."""

    kind: NetworkCheckKind
    status: NetworkCheckStatus
    target: str | None = None
    duration_ms: NonNegativeFloat
    message: Annotated[str, Field(min_length=1)]


class SupportBundleReport(StrictModel):
    """Versioned on-disk representation written to ``summary.json``."""

    schema_version: Literal["1.1"] = "1.1"
    tool_version: Annotated[str, Field(min_length=1)]
    collected_at: datetime
    source: CollectionSource
    profile: CollectionProfile = CollectionProfile.BASIC
    sanitized: bool = False
    data: CollectedData
    diagnostics: tuple[DiagnosticFinding, ...]
    network_checks: tuple[NetworkCheckResult, ...] = ()

    @model_validator(mode="after")
    def require_timezone(self) -> Self:
        if self.collected_at.utcoffset() is None:
            raise ValueError("collected_at must include a UTC offset")
        return self
