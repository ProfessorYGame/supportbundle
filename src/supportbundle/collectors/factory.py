"""Platform-aware collector selection."""

from __future__ import annotations

import platform

from supportbundle.collectors.base import Collector
from supportbundle.collectors.mock import MockCollector
from supportbundle.collectors.windows import create_windows_collector


def get_default_collector(platform_name: str | None = None) -> Collector:
    """Use live collection on Windows and deterministic mock data elsewhere."""
    effective_platform = platform_name if platform_name is not None else platform.system()
    if effective_platform.casefold() == "windows":
        return create_windows_collector()
    return MockCollector()
