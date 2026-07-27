"""Tests for strict report data contracts."""

from ipaddress import IPv4Address

import pytest
from pydantic import ValidationError

from supportbundle.collectors.mock import MockCollector
from supportbundle.models import (
    AddressFamily,
    DiskInfo,
    IPAddressInfo,
    MemoryInfo,
    SupportBundleReport,
)
from supportbundle.service import build_report


def test_mock_snapshot_populates_all_required_model_groups() -> None:
    data = MockCollector().collect()

    assert data.windows.product_name == "Microsoft Windows 11 Pro"
    assert data.memory.usage_percent == 50.0
    assert data.disks[0].name == "C:"
    assert data.network_adapters[0].ip_addresses
    assert data.network_adapters[0].dns_servers
    assert data.network_adapters[0].gateways


def test_models_reject_type_coercion_and_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        MemoryInfo(
            total_bytes="1024",  # type: ignore[arg-type]
            available_bytes=512,
            used_bytes=512,
            usage_percent=50.0,
        )

    with pytest.raises(ValidationError):
        DiskInfo(
            name="C:",
            filesystem="NTFS",
            label=None,
            total_bytes=100,
            free_bytes=50,
            health_status="Healthy",
            operational_status="OK",
            unexpected=True,  # type: ignore[call-arg]
        )


def test_memory_values_must_be_internally_consistent() -> None:
    with pytest.raises(ValidationError, match="used_bytes"):
        MemoryInfo(
            total_bytes=1024,
            available_bytes=512,
            used_bytes=500,
            usage_percent=50.0,
        )


def test_disk_free_space_cannot_exceed_capacity() -> None:
    with pytest.raises(ValidationError, match="free_bytes"):
        DiskInfo(
            name="C:",
            filesystem="NTFS",
            label=None,
            total_bytes=100,
            free_bytes=101,
            health_status="Healthy",
            operational_status="OK",
        )


def test_ip_address_family_and_prefix_are_validated() -> None:
    with pytest.raises(ValidationError, match="address_family"):
        IPAddressInfo(
            address=IPv4Address("192.0.2.10"),
            address_family=AddressFamily.IPV6,
            prefix_length=24,
        )

    with pytest.raises(ValidationError, match="prefix"):
        IPAddressInfo(
            address=IPv4Address("192.0.2.10"),
            address_family=AddressFamily.IPV4,
            prefix_length=64,
        )


def test_report_json_round_trip_preserves_strict_schema() -> None:
    report = build_report(MockCollector())

    restored = SupportBundleReport.model_validate_json(report.model_dump_json())

    assert restored == report
