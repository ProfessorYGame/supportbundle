"""Deterministic collector for development and non-Windows test runs."""

from __future__ import annotations

import json
from importlib.resources import files

from supportbundle.collectors.windows import parse_collected_data
from supportbundle.exceptions import CollectionError
from supportbundle.models import CollectedData, CollectionSource


class MockCollector:
    """Load a bundled, valid Windows snapshot without starting a process."""

    @property
    def source(self) -> CollectionSource:
        return CollectionSource.MOCK

    def collect(self) -> CollectedData:
        try:
            content = files("supportbundle.data").joinpath("mock_snapshot.json").read_text("utf-8")
            return parse_collected_data(json.loads(content))
        except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
            raise CollectionError(f"Bundled mock data is invalid: {exc}") from exc
