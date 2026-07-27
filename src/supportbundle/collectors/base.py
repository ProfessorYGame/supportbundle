"""Collector interface used by the application and tests."""

from __future__ import annotations

from typing import Protocol

from supportbundle.models import CollectedData, CollectionSource


class Collector(Protocol):
    """Anything capable of returning a complete local diagnostic snapshot."""

    @property
    def source(self) -> CollectionSource:
        """Describe where this collector obtains its data."""
        ...

    def collect(self) -> CollectedData:
        """Collect and validate a diagnostic snapshot."""
        ...
