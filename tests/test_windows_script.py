"""Regression tests for the live PowerShell payload."""

from supportbundle.collectors.windows import POWERSHELL_SCRIPT


def test_link_speed_uses_numeric_adapter_property() -> None:
    assert "$adapter.ReceiveLinkSpeed" in POWERSHELL_SCRIPT
    assert "$adapter.LinkSpeed" not in POWERSHELL_SCRIPT
