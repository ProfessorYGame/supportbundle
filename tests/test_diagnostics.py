"""Tests for deterministic problem detection."""

from ipaddress import IPv4Address

from supportbundle.collectors.mock import MockCollector
from supportbundle.diagnostics import analyze
from supportbundle.models import (
    AddressFamily,
    CollectedData,
    DiagnosticSeverity,
    IPAddressInfo,
    MemoryInfo,
    NetworkAdapterInfo,
)


def test_healthy_mock_snapshot_has_no_findings() -> None:
    assert analyze(MockCollector().collect()) == ()


def test_low_memory_and_disconnected_network_are_errors() -> None:
    original = MockCollector().collect()
    data = CollectedData(
        windows=original.windows,
        memory=MemoryInfo(
            total_bytes=10_000,
            available_bytes=400,
            used_bytes=9_600,
            usage_percent=96.0,
        ),
        disks=original.disks,
        network_adapters=(
            NetworkAdapterInfo(
                name="Disconnected adapter",
                interface_alias="Ethernet",
                interface_index=1,
                status="Disconnected",
                mac_address=None,
                link_speed_bps=None,
            ),
        ),
    )

    findings = analyze(data)

    assert {finding.code for finding in findings} == {
        "MEMORY_CRITICALLY_LOW",
        "NO_ACTIVE_NETWORK_ADAPTER",
    }
    assert all(finding.severity is DiagnosticSeverity.ERROR for finding in findings)


def test_apipa_dns_and_gateway_rules_are_reported() -> None:
    original = MockCollector().collect()
    adapter = NetworkAdapterInfo(
        name="DHCP adapter",
        interface_alias="Ethernet",
        interface_index=2,
        status="Up",
        mac_address=None,
        link_speed_bps=100_000_000,
        ip_addresses=(
            IPAddressInfo(
                address=IPv4Address("169.254.20.30"),
                address_family=AddressFamily.IPV4,
                prefix_length=16,
            ),
        ),
    )
    data = CollectedData(
        windows=original.windows,
        memory=original.memory,
        disks=original.disks,
        network_adapters=(adapter,),
    )

    codes = {finding.code for finding in analyze(data)}

    assert codes == {
        "APIPA_ADDRESS_DETECTED",
        "DEFAULT_GATEWAY_MISSING",
        "DNS_NOT_CONFIGURED",
    }
