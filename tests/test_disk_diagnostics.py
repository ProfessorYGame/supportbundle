"""Boundary tests for volume free-space analysis."""

from __future__ import annotations

from supportbundle.collectors.mock import MockCollector
from supportbundle.diagnostics import GIBIBYTE, analyze
from supportbundle.models import CollectedData, DiskInfo, VolumePurpose


def _data_with_disk(disk: DiskInfo) -> CollectedData:
    original = MockCollector().collect()
    return CollectedData(
        windows=original.windows,
        memory=original.memory,
        disks=(disk,),
        network_adapters=original.network_adapters,
        active_network_path=original.active_network_path,
    )


def _disk(
    *,
    name: str,
    total_bytes: int,
    free_bytes: int,
    drive_letter: str | None,
    purpose: VolumePurpose,
    hidden: bool = False,
) -> DiskInfo:
    return DiskInfo(
        name=name,
        drive_letter=drive_letter,
        mount_points=(() if drive_letter is None else (f"{drive_letter}\\",)),
        filesystem="NTFS",
        label=None,
        total_bytes=total_bytes,
        free_bytes=free_bytes,
        health_status="Healthy",
        operational_status="OK",
        purpose=purpose,
        is_system_volume=purpose is VolumePurpose.SYSTEM,
        is_hidden=hidden,
    )


def test_small_hidden_recovery_volume_with_five_percent_free_is_ignored() -> None:
    recovery = _disk(
        name=r"\\?\Volume{11111111-1111-1111-1111-111111111111}" + "\\",
        total_bytes=GIBIBYTE,
        free_bytes=GIBIBYTE // 20,
        drive_letter=None,
        purpose=VolumePurpose.RECOVERY,
        hidden=True,
    )

    codes = {finding.code for finding in analyze(_data_with_disk(recovery))}

    assert "DISK_SPACE_LOW" not in codes
    assert "DISK_SPACE_CRITICALLY_LOW" not in codes


def test_system_drive_with_five_percent_free_creates_warning() -> None:
    system_drive = _disk(
        name="C:",
        total_bytes=100 * GIBIBYTE,
        free_bytes=5 * GIBIBYTE,
        drive_letter="C:",
        purpose=VolumePurpose.SYSTEM,
    )

    findings = analyze(_data_with_disk(system_drive))

    assert [finding.code for finding in findings] == ["DISK_SPACE_LOW"]


def test_regular_lettered_drive_with_sufficient_space_passes() -> None:
    data_drive = _disk(
        name="D:",
        total_bytes=100 * GIBIBYTE,
        free_bytes=50 * GIBIBYTE,
        drive_letter="D:",
        purpose=VolumePurpose.DATA,
    )

    assert analyze(_data_with_disk(data_drive)) == ()
