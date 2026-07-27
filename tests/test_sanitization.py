"""Tests for deterministic report sanitization."""

from __future__ import annotations

from ipaddress import IPv4Address

from supportbundle.collectors.mock import MockCollector
from supportbundle.models import CollectedData, DiskInfo, SupportBundleReport, VolumePurpose
from supportbundle.sanitization import sanitize_report
from supportbundle.service import build_report


def test_default_identifiers_are_stably_masked_across_report_sections() -> None:
    report = sanitize_report(build_report(MockCollector()))
    adapter = report.data.network_adapters[0]
    path = report.data.active_network_path

    assert report.sanitized is True
    assert report.data.windows.computer_name == "COMPUTER-01"
    assert adapter.mac_address == "MAC-01"
    assert all(str(item.address).startswith("PRIVATE-IP-") for item in adapter.ip_addresses)
    assert path is not None
    assert path.gateway == adapter.gateways[0].address
    assert path.dns_servers[0].address == adapter.dns_servers[0].address


def test_volume_guid_user_path_and_label_are_masked() -> None:
    original = build_report(MockCollector())
    guid = r"\\?\Volume{11111111-1111-1111-1111-111111111111}" + "\\"
    disk = DiskInfo(
        name=guid,
        drive_letter=None,
        mount_points=(guid, "C:\\", r"C:\Users\Alice\Diagnostics"),
        filesystem="NTFS",
        label="Alice backups",
        total_bytes=100 * 1024**3,
        free_bytes=50 * 1024**3,
        health_status="Unhealthy",
        operational_status="Degraded",
        purpose=VolumePurpose.DATA,
        is_system_volume=False,
        is_hidden=False,
    )
    data = CollectedData(
        windows=original.data.windows,
        memory=original.data.memory,
        disks=(disk,),
        network_adapters=original.data.network_adapters,
        active_network_path=original.data.active_network_path,
    )
    report = SupportBundleReport(
        tool_version=original.tool_version,
        collected_at=original.collected_at,
        source=original.source,
        data=data,
        diagnostics=original.diagnostics,
    )

    sanitized = sanitize_report(report)
    sanitized_disk = sanitized.data.disks[0]

    assert sanitized_disk.name == "VOLUME-01"
    assert sanitized_disk.mount_points == ("VOLUME-01", "C:\\", "PATH-01")
    assert sanitized_disk.label == "VOLUME-LABEL-01"


def test_loopback_address_may_remain_unsanitized() -> None:
    report = build_report(MockCollector())
    adapter = report.data.network_adapters[0]
    loopback = adapter.ip_addresses[0].model_copy(update={"address": IPv4Address("127.0.0.1")})
    data = report.data.model_copy(
        update={"network_adapters": (adapter.model_copy(update={"ip_addresses": (loopback,)}),)}
    )
    report = report.model_copy(update={"data": data})

    sanitized = sanitize_report(report)

    assert sanitized.data.network_adapters[0].ip_addresses[0].address == IPv4Address("127.0.0.1")
