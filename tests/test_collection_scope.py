"""Tests that constrain collection to the documented diagnostic scope."""

from __future__ import annotations

import json
from importlib.resources import files

from supportbundle.collectors.windows import POWERSHELL_SCRIPT


def test_powershell_does_not_collect_user_content_or_secrets() -> None:
    lowered = POWERSHELL_SCRIPT.casefold()
    prohibited_terms = (
        "browser",
        "credential",
        "get-childitem",
        "get-clipboard",
        "get-content",
        "history",
        "password",
        "secret",
        "token",
    )

    assert not any(term in lowered for term in prohibited_terms)


def test_mock_snapshot_contains_only_documentation_identifiers() -> None:
    content = files("supportbundle.data").joinpath("mock_snapshot.json").read_text("utf-8")
    payload = json.loads(content)
    adapter = payload["network_adapters"][0]

    assert payload["windows"]["computer_name"] == "SUPPORT-TEST"
    assert adapter["mac_address"].startswith("02-")
    assert {entry["address"] for entry in adapter["ip_addresses"]} == {
        "192.0.2.10",
        "2001:db8::10",
    }
