"""Presentation-only view model for the standalone HTML report."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime

from supportbundle.diagnostics import summarize
from supportbundle.models import (
    CollectionProfile,
    CollectionSource,
    DiagnosticFinding,
    DiagnosticSeverity,
    NetworkAdapterInfo,
    NetworkCheckKind,
    NetworkCheckStatus,
    SupportBundleReport,
    VolumePurpose,
)

_PROFILE_LABELS = {
    CollectionProfile.BASIC: "базовый",
    CollectionProfile.NETWORK: "сетевой",
    CollectionProfile.FULL: "полный",
}
_OVERALL_STATUS_LABELS = {
    "OK": "OK",
    "WARNING": "ПРЕДУПРЕЖДЕНИЕ",
    "CRITICAL": "КРИТИЧЕСКИЙ",
}
_VOLUME_PURPOSE_LABELS = {
    VolumePurpose.SYSTEM: "системный",
    VolumePurpose.DATA: "пользовательский",
    VolumePurpose.RECOVERY: "восстановление",
    VolumePurpose.EFI: "EFI",
    VolumePurpose.SERVICE: "служебный",
    VolumePurpose.UNKNOWN: "неизвестно",
}
_NETWORK_CHECK_LABELS = {
    NetworkCheckKind.GATEWAY_REACHABILITY: "Доступность основного шлюза",
    NetworkCheckKind.DNS_RESOLUTION: "Разрешение DNS-имени",
}
_NETWORK_STATUS_LABELS = {
    NetworkCheckStatus.PASSED: "Успешно",
    NetworkCheckStatus.FAILED: "Ошибка",
    NetworkCheckStatus.SKIPPED: "Пропущено",
    NetworkCheckStatus.ERROR: "Недоступно",
}
_NETWORK_MESSAGES = {
    (NetworkCheckKind.GATEWAY_REACHABILITY, NetworkCheckStatus.PASSED): ("Основной шлюз доступен."),
    (NetworkCheckKind.GATEWAY_REACHABILITY, NetworkCheckStatus.FAILED): (
        "Основной шлюз не ответил на проверку доступности."
    ),
    (NetworkCheckKind.GATEWAY_REACHABILITY, NetworkCheckStatus.SKIPPED): (
        "Проверка пропущена: активный путь IPv4 отсутствует."
    ),
    (NetworkCheckKind.GATEWAY_REACHABILITY, NetworkCheckStatus.ERROR): (
        "Проверка основного шлюза недоступна."
    ),
    (NetworkCheckKind.DNS_RESOLUTION, NetworkCheckStatus.PASSED): ("DNS-имя успешно разрешено."),
    (NetworkCheckKind.DNS_RESOLUTION, NetworkCheckStatus.FAILED): ("Не удалось разрешить DNS-имя."),
    (NetworkCheckKind.DNS_RESOLUTION, NetworkCheckStatus.SKIPPED): (
        "Проверка пропущена: активный путь IPv4 отсутствует."
    ),
    (NetworkCheckKind.DNS_RESOLUTION, NetworkCheckStatus.ERROR): (
        "Проверка разрешения DNS-имени недоступна."
    ),
}
_SEVERITY_LABELS = {
    DiagnosticSeverity.INFO: "Информация",
    DiagnosticSeverity.WARNING: "Предупреждение",
    DiagnosticSeverity.CRITICAL: "Критическая проблема",
}
_FINDING_TEXTS = {
    "MEMORY_CRITICALLY_LOW": (
        "Доступно менее 5% физической памяти.",
        (
            "Закройте приложения с высоким потреблением памяти или исследуйте "
            "устойчивую нагрузку на память."
        ),
    ),
    "MEMORY_LOW": (
        "Доступно мало физической памяти.",
        "Проверьте крупнейших потребителей памяти и недавние изменения нагрузки.",
    ),
    "NO_ACTIVE_NETWORK_ADAPTER": (
        "Ни один сетевой адаптер не находится в состоянии Up.",
        "Проверьте кабель, состояние Wi-Fi и ожидаемый адаптер в параметрах Windows.",
    ),
    "DNS_NOT_CONFIGURED": (
        "Для активного сетевого пути не настроены DNS-серверы.",
        "Проверьте утверждённую конфигурацию DHCP или статических DNS-серверов.",
    ),
    "DEFAULT_GATEWAY_MISSING": (
        "Не настроен пригодный активный маршрут IPv4 по умолчанию.",
        "Проверьте утверждённую конфигурацию DHCP или статического шлюза.",
    ),
    "APIPA_ADDRESS_DETECTED": (
        "Активному адаптеру назначен автоматический адрес из диапазона 169.254.0.0/16.",
        "Проверьте доступность DHCP и ожидаемую IP-конфигурацию адаптера.",
    ),
    "NETWORK_GATEWAY_UNREACHABLE": (
        "Основной шлюз IPv4 не ответил на проверку доступности.",
        "Проверьте локальное подключение, настроенный шлюз и политику ICMP.",
    ),
    "NETWORK_DNS_RESOLUTION_FAILED": (
        "Проверка разрешения DNS-имени завершилась неуспешно.",
        "Проверьте доступность DNS-сервера и утверждённую конфигурацию разрешения имён.",
    ),
}
_SOURCE_LABELS = {
    CollectionSource.WINDOWS: "Windows",
    CollectionSource.MOCK: "макетные данные",
}


@dataclass(frozen=True, slots=True)
class ViewField:
    """One prepared label/value pair."""

    label: str
    value: str


@dataclass(frozen=True, slots=True)
class DiskView:
    """Prepared disk table row."""

    name: str
    mount_points: str
    filesystem: str
    label: str
    total: str
    free: str
    free_percent: str
    health: str
    purpose: str


@dataclass(frozen=True, slots=True)
class AdapterView:
    """Prepared active-adapter table row."""

    name: str
    alias: str
    interface_index: str
    mac_address: str
    link_speed: str
    addresses: str
    dns_servers: str
    gateways: str
    row_class: str
    route_label: str


@dataclass(frozen=True, slots=True)
class FindingView:
    """Prepared finding and recommendation."""

    severity: str
    severity_class: str
    code: str
    message: str
    recommendation: str


@dataclass(frozen=True, slots=True)
class NetworkCheckView:
    """Prepared active network-check result."""

    name: str
    status: str
    status_class: str
    target: str
    duration: str
    message: str


@dataclass(frozen=True, slots=True)
class HtmlReportView:
    """Fully prepared data consumed by the Jinja2 template."""

    tool_version: str
    collected_at: str
    profile: str
    sanitized: str
    status: str
    status_class: str
    critical: int
    warnings: int
    passed: int
    windows: tuple[ViewField, ...]
    memory: tuple[ViewField, ...]
    disks: tuple[DiskView, ...]
    active_network_path: tuple[ViewField, ...] | None
    active_adapters: tuple[AdapterView, ...]
    findings: tuple[FindingView, ...]
    network_checks: tuple[NetworkCheckView, ...]
    technical: tuple[ViewField, ...]


def build_html_view(report: SupportBundleReport) -> HtmlReportView:
    """Build display strings and counters without putting logic in the template."""
    counts = summarize(
        report.data,
        report.diagnostics,
        network_checks=report.network_checks,
    )
    windows = report.data.windows
    memory = report.data.memory
    path = report.data.active_network_path
    path_view = None
    if path is not None:
        path_view = (
            ViewField("Интерфейс", path.interface_alias),
            ViewField("Индекс интерфейса", str(path.interface_index)),
            ViewField("Шлюз", str(path.gateway)),
            ViewField("DNS-серверы", _join_values(str(item.address) for item in path.dns_servers)),
            ViewField("Метрика маршрута", str(path.route_metric)),
            ViewField("Метрика интерфейса", str(path.interface_metric)),
        )

    return HtmlReportView(
        tool_version=report.tool_version,
        collected_at=_format_datetime(report.collected_at),
        profile=_PROFILE_LABELS[report.profile],
        sanitized="Да" if report.sanitized else "Нет",
        status=_OVERALL_STATUS_LABELS[counts.status],
        status_class=counts.status.casefold(),
        critical=counts.critical,
        warnings=counts.warnings,
        passed=counts.passed,
        windows=(
            ViewField("Редакция", windows.product_name),
            ViewField("Версия", windows.version),
            ViewField("Сборка", windows.build_number),
            ViewField("Архитектура", windows.architecture),
            ViewField("Имя компьютера", windows.computer_name),
            ViewField("Последняя загрузка", _format_datetime(windows.last_boot_time)),
        ),
        memory=(
            ViewField("Всего", format_size(memory.total_bytes)),
            ViewField("Доступно", format_size(memory.available_bytes)),
            ViewField("Использовано", format_size(memory.used_bytes)),
            ViewField("Загрузка", format_percent(memory.usage_percent)),
        ),
        disks=tuple(
            DiskView(
                name=disk.name,
                mount_points=_join_values(disk.mount_points),
                filesystem=disk.filesystem or "—",
                label=disk.label or "—",
                total=format_size(disk.total_bytes),
                free=format_size(disk.free_bytes),
                free_percent=(
                    format_percent((disk.free_bytes / disk.total_bytes) * 100)
                    if disk.total_bytes
                    else "—"
                ),
                health=f"{disk.health_status} / {disk.operational_status}",
                purpose=_VOLUME_PURPOSE_LABELS[disk.purpose],
            )
            for disk in report.data.disks
        ),
        active_network_path=path_view,
        active_adapters=tuple(
            _adapter_view(adapter, path.interface_index if path is not None else None)
            for adapter in report.data.network_adapters
            if adapter.status.casefold() == "up"
            and (
                bool(adapter.ip_addresses)
                or (path is not None and adapter.interface_index == path.interface_index)
            )
        ),
        findings=tuple(_finding_view(finding) for finding in report.diagnostics),
        network_checks=tuple(
            NetworkCheckView(
                name=_NETWORK_CHECK_LABELS[check.kind],
                status=_NETWORK_STATUS_LABELS[check.status],
                status_class=check.status.value,
                target=check.target or "—",
                duration=f"{check.duration_ms:.1f} мс",
                message=_NETWORK_MESSAGES[(check.kind, check.status)],
            )
            for check in report.network_checks
        ),
        technical=(
            ViewField("Версия схемы", report.schema_version),
            ViewField("Источник", _SOURCE_LABELS[report.source]),
            ViewField("Всего дисков", str(len(report.data.disks))),
            ViewField("Всего адаптеров", str(len(report.data.network_adapters))),
            ViewField("Сетевых проверок", str(len(report.network_checks))),
        ),
    )


def format_size(byte_count: int) -> str:
    """Format a non-negative byte count with binary human-readable units."""
    units = ("Б", "КБ", "МБ", "ГБ", "ТБ")
    value = float(byte_count)
    unit = units[0]
    for candidate in units:
        unit = candidate
        if value < 1024 or candidate == units[-1]:
            break
        value /= 1024
    return f"{value:.1f} {unit}"


def format_percent(value: float) -> str:
    """Format a percentage to exactly one decimal place."""
    return f"{value:.1f}%"


def _adapter_view(
    adapter: NetworkAdapterInfo,
    primary_interface_index: int | None,
) -> AdapterView:
    is_primary = adapter.interface_index == primary_interface_index
    return AdapterView(
        name=adapter.name,
        alias=adapter.interface_alias,
        interface_index=str(adapter.interface_index),
        mac_address=adapter.mac_address or "—",
        link_speed=_format_link_speed(adapter.link_speed_bps),
        addresses=_join_values(
            f"{item.address}/{item.prefix_length}" for item in adapter.ip_addresses
        ),
        dns_servers=_join_values(str(item.address) for item in adapter.dns_servers),
        gateways=_join_values(str(item.address) for item in adapter.gateways),
        row_class="primary-route" if is_primary else "",
        route_label="Основной маршрут" if is_primary else "",
    )


def _finding_view(finding: DiagnosticFinding) -> FindingView:
    message, recommendation = _localize_finding(finding)
    return FindingView(
        severity=_SEVERITY_LABELS[finding.severity],
        severity_class=finding.severity.value,
        code=finding.code,
        message=message,
        recommendation=recommendation,
    )


def _localize_finding(finding: DiagnosticFinding) -> tuple[str, str]:
    translated = _FINDING_TEXTS.get(finding.code)
    if translated is not None:
        return translated

    if finding.code == "DISK_SPACE_CRITICALLY_LOW":
        volume = _finding_volume(finding.message)
        return (
            f"На томе {volume} свободно менее 5% места.",
            "Проверьте крупные файлы и утверждённые процедуры очистки этого тома.",
        )
    if finding.code == "DISK_SPACE_LOW":
        volume = _finding_volume(finding.message)
        return (
            f"На томе {volume} свободно менее 10% места.",
            "Запланируйте увеличение свободного места до полного заполнения тома.",
        )
    if finding.code == "DISK_HEALTH_NOT_HEALTHY":
        volume = _finding_volume(finding.message)
        return (
            f"Том {volume} сообщает о неудовлетворительном состоянии.",
            "Передайте проблему на диагностику хранилища и защитите важные данные.",
        )
    return finding.message, finding.recommendation


def _finding_volume(message: str) -> str:
    prefix = "Volume "
    if not message.startswith(prefix):
        return "—"
    return message.removeprefix(prefix).split(maxsplit=1)[0]


def _format_datetime(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%d.%m.%Y %H:%M:%S UTC")


def _format_link_speed(value: int | None) -> str:
    if value is None:
        return "—"
    return f"{value / 1_000_000:.1f} Мбит/с"


def _join_values(values: Iterable[object]) -> str:
    prepared = tuple(str(value) for value in values)
    return ", ".join(prepared) if prepared else "—"
