"""Application service for collection and analysis."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from supportbundle import __version__
from supportbundle.collectors.base import Collector
from supportbundle.diagnostics import analyze, analyze_network_checks
from supportbundle.models import CollectionProfile, NetworkCheckResult, SupportBundleReport
from supportbundle.network_checks import NetworkChecker, get_default_network_checker


def utc_now() -> datetime:
    """Return an aware UTC timestamp."""
    return datetime.now(UTC)


def build_report(
    collector: Collector,
    *,
    profile: CollectionProfile = CollectionProfile.BASIC,
    network_checker: NetworkChecker | None = None,
    clock: Callable[[], datetime] = utc_now,
) -> SupportBundleReport:
    """Collect data, run diagnostic rules, and create a versioned report."""
    data = collector.collect()
    network_checks: tuple[NetworkCheckResult, ...] = ()
    if profile.includes_network_checks:
        checker = network_checker if network_checker is not None else get_default_network_checker()
        network_checks = checker.check(data)
    return SupportBundleReport(
        tool_version=__version__,
        collected_at=clock(),
        source=collector.source,
        profile=profile,
        data=data,
        diagnostics=analyze(data) + analyze_network_checks(network_checks),
        network_checks=network_checks,
    )
