"""Tests for timezone-aware persisted timestamps."""

from datetime import datetime

import pytest
from pydantic import ValidationError

from supportbundle.collectors.mock import MockCollector
from supportbundle.models import SupportBundleReport, WindowsInfo
from supportbundle.service import build_report


def test_windows_boot_time_rejects_naive_datetime() -> None:
    with pytest.raises(ValidationError, match="UTC offset"):
        WindowsInfo(
            product_name="Windows",
            version="10.0",
            build_number="26100",
            architecture="64-bit",
            computer_name="TEST",
            last_boot_time=datetime(2026, 7, 27, 10, 0),
        )


def test_report_timestamp_rejects_naive_datetime() -> None:
    report = build_report(MockCollector())

    with pytest.raises(ValidationError, match="UTC offset"):
        SupportBundleReport(
            tool_version=report.tool_version,
            collected_at=datetime(2026, 7, 27, 10, 0),
            source=report.source,
            data=report.data,
            diagnostics=report.diagnostics,
        )


def test_collected_at_is_utc_and_boot_offset_is_preserved() -> None:
    report = build_report(MockCollector())

    assert report.collected_at.utcoffset() is not None
    assert report.collected_at.utcoffset().total_seconds() == 0
    assert report.data.windows.last_boot_time.utcoffset() is not None
