"""Tests for deterministic primary IPv4 route selection."""

from __future__ import annotations

from ipaddress import IPv4Address

from supportbundle.collectors.mock import MockCollector
from supportbundle.models import (
    AddressFamily,
    DnsServerInfo,
    IPAddressInfo,
    NetworkAdapterInfo,
)
from supportbundle.network import DefaultRouteInfo, select_active_network_path


def _adapter(
    index: int,
    address: str,
    *,
    status: str = "Up",
    name: str = "Ethernet adapter",
) -> NetworkAdapterInfo:
    return NetworkAdapterInfo(
        name=name,
        interface_alias=f"Adapter {index}",
        interface_index=index,
        status=status,
        mac_address=None,
        link_speed_bps=None,
        ip_addresses=(
            IPAddressInfo(
                address=IPv4Address(address),
                address_family=AddressFamily.IPV4,
                prefix_length=24,
            ),
        ),
        dns_servers=(
            DnsServerInfo(
                address=IPv4Address("192.0.2.53"),
                address_family=AddressFamily.IPV4,
            ),
        ),
    )


def _route(
    index: int,
    gateway: str,
    route_metric: int,
    interface_metric: int,
) -> DefaultRouteInfo:
    return DefaultRouteInfo(
        interface_index=index,
        gateway=IPv4Address(gateway),
        route_metric=route_metric,
        interface_metric=interface_metric,
    )


def test_lowest_route_plus_interface_metric_wins() -> None:
    adapters = (
        _adapter(1, "192.0.2.10"),
        _adapter(2, "198.51.100.10"),
    )
    routes = (
        _route(1, "192.0.2.1", route_metric=20, interface_metric=5),
        _route(2, "198.51.100.1", route_metric=1, interface_metric=50),
    )

    selected = select_active_network_path(adapters, routes)

    assert selected is not None
    assert selected.interface_index == 1
    assert selected.gateway == IPv4Address("192.0.2.1")
    assert selected.route_metric == 20
    assert selected.interface_metric == 5
    assert selected.dns_servers == adapters[0].dns_servers


def test_unusable_adapters_are_never_selected() -> None:
    adapters = (
        _adapter(1, "192.0.2.10"),
        _adapter(2, "198.51.100.10", status="Disconnected"),
        _adapter(3, "203.0.113.10", status="Not Present"),
        _adapter(4, "169.254.10.20"),
        _adapter(5, "127.0.0.1", name="Microsoft KM-TEST Loopback Adapter"),
        _adapter(6, "198.51.100.20", name="Virtual adapter without route"),
    )
    routes = (
        _route(1, "192.0.2.1", 50, 50),
        _route(2, "198.51.100.1", 0, 0),
        _route(3, "203.0.113.1", 0, 0),
        _route(4, "169.254.10.1", 0, 0),
        _route(5, "127.0.0.1", 0, 0),
    )

    selected = select_active_network_path(adapters, routes)

    assert selected is not None
    assert selected.interface_index == 1


def test_no_usable_default_route_returns_none_and_keeps_all_adapters() -> None:
    adapters = (_adapter(1, "169.254.10.20"), _adapter(2, "192.0.2.20"))

    assert select_active_network_path(adapters, ()) is None
    assert len(adapters) == 2


def test_mock_snapshot_exposes_active_network_path() -> None:
    data = MockCollector().collect()

    assert data.active_network_path is not None
    assert data.active_network_path.interface_index == 7
    assert data.active_network_path.gateway == IPv4Address("192.0.2.1")
    assert len(data.network_adapters) == 1
