"""Application service for collection and analysis."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from supportbundle import __version__
from supportbundle.collectors.base import Collector
from supportbundle.diagnostics import analyze
from supportbundle.models import SupportBundleReport


def utc_now() -> datetime:
    """Return an aware UTC timestamp."""
    return datetime.now(UTC)


def build_report(
    collector: Collector,
    *,
    clock: Callable[[], datetime] = utc_now,
) -> SupportBundleReport:
    """Collect data, run diagnostic rules, and create a versioned report."""
    data = collector.collect()
    return SupportBundleReport(
        tool_version=__version__,
        collected_at=clock(),
        source=collector.source,
        data=data,
        diagnostics=analyze(data),
    )
