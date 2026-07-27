"""Regression test for adapters without nested DNS configuration."""

from supportbundle.collectors.windows import POWERSHELL_SCRIPT


def test_dns_servers_are_collected_by_interface_index() -> None:
    assert "Get-DnsClientServerAddress" in POWERSHELL_SCRIPT
    assert "$configuration.DNSServer.ServerAddresses" not in POWERSHELL_SCRIPT
