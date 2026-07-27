"""Regression tests for identifiers embedded in diagnostic text."""

from supportbundle.collectors.mock import MockCollector
from supportbundle.diagnostics import analyze
from supportbundle.models import CollectedData, DiskInfo, SupportBundleReport, VolumePurpose
from supportbundle.sanitization import sanitize_report
from supportbundle.service import build_report


def test_volume_identifier_is_removed_from_diagnostic_messages() -> None:
    original = build_report(MockCollector())
    guid = r"\\?\Volume{11111111-1111-1111-1111-111111111111}" + "\\"
    disk = DiskInfo(
        name=guid,
        drive_letter=None,
        mount_points=(guid, r"C:\Users\Alice\Diagnostics"),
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
        diagnostics=analyze(data),
    )

    sanitized = sanitize_report(report)

    assert sanitized.diagnostics
    assert guid not in sanitized.diagnostics[0].message
    assert "VOLUME-01" in sanitized.diagnostics[0].message
