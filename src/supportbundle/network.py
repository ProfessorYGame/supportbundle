"""Selection of the preferred active IPv4 network path."""

from __future__ import annotations

from ipaddress import IPv4Address

from supportbundle.models import (
    ActiveNetworkPath,
    IPAddressInfo,
    NetworkAdapterInfo,
    NonNegativeInt,
    StrictModel,
)


class DefaultRouteInfo(StrictModel):
    """An active IPv4 default route returned by Windows."""

    interface_index: NonNegativeInt
    gateway: IPv4Address
    route_metric: NonNegativeInt
    interface_metric: NonNegativeInt


def select_active_network_path(
    adapters: tuple[NetworkAdapterInfo, ...],
    routes: tuple[DefaultRouteInfo, ...],
) -> ActiveNetworkPath | None:
    """Choose the usable route with the lowest route-plus-interface metric."""
    adapters_by_index = {adapter.interface_index: adapter for adapter in adapters}
    candidates: list[tuple[DefaultRouteInfo, NetworkAdapterInfo]] = []
    for route in routes:
        adapter = adapters_by_index.get(route.interface_index)
        if adapter is None or not _is_usable_adapter(adapter):
            continue
        if route.gateway.is_unspecified or route.gateway.is_loopback or route.gateway.is_link_local:
            continue
        candidates.append((route, adapter))

    if not candidates:
        return None

    route, adapter = min(
        candidates,
        key=lambda item: (
            item[0].route_metric + item[0].interface_metric,
            item[0].route_metric,
            item[0].interface_metric,
            item[0].interface_index,
            int(item[0].gateway),
        ),
    )
    return ActiveNetworkPath(
        interface_index=adapter.interface_index,
        interface_alias=adapter.interface_alias,
        gateway=route.gateway,
        dns_servers=adapter.dns_servers,
        route_metric=route.route_metric,
        interface_metric=route.interface_metric,
    )


def _is_usable_adapter(adapter: NetworkAdapterInfo) -> bool:
    if adapter.status.casefold() != "up":
        return False
    combined_name = f"{adapter.name} {adapter.interface_alias}".casefold()
    if "loopback" in combined_name:
        return False
    ipv4_addresses = tuple(
        address.address
        for address in adapter.ip_addresses
        if isinstance(address, IPAddressInfo) and isinstance(address.address, IPv4Address)
    )
    return any(
        not address.is_loopback and not address.is_link_local and not address.is_unspecified
        for address in ipv4_addresses
    )
