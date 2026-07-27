"""Public collector interfaces and implementations."""

from supportbundle.collectors.base import Collector
from supportbundle.collectors.factory import get_default_collector
from supportbundle.collectors.mock import MockCollector
from supportbundle.collectors.windows import WindowsCollector

__all__ = ["Collector", "MockCollector", "WindowsCollector", "get_default_collector"]
