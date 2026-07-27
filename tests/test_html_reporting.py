"""Tests for secure standalone HTML rendering and format export."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from importlib.resources import files
from pathlib import Path

import pytest

from supportbundle.collectors.mock import MockCollector
from supportbundle.exceptions import ReportWriteError
from supportbundle.html_report import TEMPLATE_RESOURCE, render_html
from supportbundle.html_view import build_html_view, format_percent, format_size
from supportbundle.models import (
    CollectionProfile,
    NetworkCheckKind,
    NetworkCheckResult,
    NetworkCheckStatus,
    ReportFormat,
    VolumePurpose,
)
from supportbundle.network_checks import MockNetworkChecker
from supportbundle.reporting import export_report, save_html_report
from supportbundle.sanitization import sanitize_report
from supportbundle.service import build_report


@pytest.mark.parametrize(
    ("report_format", "expected"),
    [
        (ReportFormat.JSON, {"summary.json"}),
        (ReportFormat.HTML, {"report.html"}),
        (ReportFormat.ALL, {"summary.json", "report.html"}),
    ],
)
def test_export_creates_only_requested_files(
    report_format: ReportFormat,
    expected: set[str],
    tmp_path: Path,
) -> None:
    output = tmp_path / report_format.value

    destinations = export_report(build_report(MockCollector()), output, report_format)

    assert {path.name for path in destinations} == expected
    assert {path.name for path in output.iterdir()} == expected


def test_html_is_standalone_utf8_and_contains_cyrillic(tmp_path: Path) -> None:
    destination = save_html_report(build_report(MockCollector()), tmp_path)
    raw = destination.read_bytes()
    html = raw.decode("utf-8")

    assert "SupportBundle" in html
    assert "\u041e\u0431\u0449\u0438\u0439 \u0441\u0442\u0430\u0442\u0443\u0441" in html
    assert '<meta charset="utf-8">' in html
    assert "<script" not in html.casefold()
    assert "https://" not in html.casefold()
    assert "http://" not in html.casefold()


def test_html_escapes_collected_values() -> None:
    report = build_report(MockCollector())
    unsafe_name = '<img src=x onerror="alert(1)"> & Support'
    windows = report.data.windows.model_copy(update={"computer_name": unsafe_name})
    data = report.data.model_copy(update={"windows": windows})

    html = render_html(report.model_copy(update={"data": data}))

    assert unsafe_name not in html
    assert "&lt;img src=x onerror=&#34;alert(1)&#34;&gt; &amp; Support" in html
    assert "<script" not in html.casefold()


def test_html_handles_empty_adapters_and_missing_active_path() -> None:
    report = build_report(MockCollector())
    data = report.data.model_copy(update={"network_adapters": (), "active_network_path": None})

    html = render_html(report.model_copy(update={"data": data}))

    expected_adapters = (
        "\u0410\u043a\u0442\u0438\u0432\u043d\u044b\u0435 "
        "\u0441\u0435\u0442\u0435\u0432\u044b\u0435 "
        "\u0430\u0434\u0430\u043f\u0442\u0435\u0440\u044b "
        "\u043e\u0442\u0441\u0443\u0442\u0441\u0442\u0432\u0443\u044e\u0442"
    )
    expected_path = (
        "\u0410\u043a\u0442\u0438\u0432\u043d\u044b\u0439 IPv4-"
        "\u043c\u0430\u0440\u0448\u0440\u0443\u0442 "
        "\u043e\u0442\u0441\u0443\u0442\u0441\u0442\u0432\u0443\u0435\u0442"
    )
    assert expected_adapters in html
    assert expected_path in html


def test_sanitized_identifiers_match_between_json_and_html(tmp_path: Path) -> None:
    report = build_report(
        MockCollector(),
        profile=CollectionProfile.NETWORK,
        network_checker=MockNetworkChecker(),
    )
    sanitized = sanitize_report(report)

    export_report(sanitized, tmp_path, ReportFormat.ALL)

    document = json.loads((tmp_path / "summary.json").read_text("utf-8"))
    html = (tmp_path / "report.html").read_text("utf-8")
    computer_name = document["data"]["windows"]["computer_name"]
    gateway = document["data"]["active_network_path"]["gateway"]
    assert computer_name in html
    assert gateway in html
    assert "SUPPORT-TEST" not in html
    assert "192.0.2.1" not in html


def test_html_temporary_file_is_removed_when_write_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_fsync(file_descriptor: int) -> None:
        del file_descriptor
        raise OSError("simulated HTML flush failure")

    monkeypatch.setattr("supportbundle.reporting.os.fsync", fail_fsync)

    with pytest.raises(ReportWriteError, match="simulated HTML flush failure"):
        save_html_report(build_report(MockCollector()), tmp_path)

    assert not (tmp_path / "report.html").exists()
    assert list(tmp_path.glob(".report.*.tmp")) == []


def test_template_is_a_readable_package_resource() -> None:
    resource = files("supportbundle.templates").joinpath(TEMPLATE_RESOURCE)

    assert resource.is_file()
    assert "<!doctype html>" in resource.read_text("utf-8").casefold()


def test_human_readable_formatters() -> None:
    assert format_size(0) == "0.0 \u0411"
    assert format_size(1024) == "1.0 \u041a\u0411"
    assert format_size(1024**3) == "1.0 \u0413\u0411"
    assert format_size(1024**4) == "1.0 \u0422\u0411"
    assert format_percent(12.345) == "12.3%"


def test_html_uses_russian_labels_and_readable_utc_dates() -> None:
    report = build_report(
        MockCollector(),
        profile=CollectionProfile.NETWORK,
        network_checker=MockNetworkChecker(),
        clock=lambda: datetime(2026, 7, 27, 20, 41, 6, tzinfo=UTC),
    )

    html = render_html(report)

    for label in (
        "Критические",
        "Предупреждения",
        "Успешные проверки",
        "Профиль",
        "Сведения \u043e Windows",
    ):
        assert label in html
    assert "27.07.2026 20:41:06 UTC" in html
    assert ">сетевой<" in html
    assert ">Critical<" not in html
    assert ">Warnings<" not in html
    assert ">Passed<" not in html
    assert ">Profile<" not in html
    assert "<h2>Windows</h2>" not in html


@pytest.mark.parametrize(
    ("purpose", "localized"),
    [
        (VolumePurpose.SYSTEM, "системный"),
        (VolumePurpose.DATA, "пользовательский"),
        (VolumePurpose.RECOVERY, "восстановление"),
        (VolumePurpose.EFI, "EFI"),
        (VolumePurpose.SERVICE, "служебный"),
        (VolumePurpose.UNKNOWN, "неизвестно"),
    ],
)
def test_volume_purpose_is_localized_only_in_html_view(
    purpose: VolumePurpose,
    localized: str,
) -> None:
    report = build_report(MockCollector())
    disk = report.data.disks[0].model_copy(update={"purpose": purpose})
    data = report.data.model_copy(update={"disks": (disk,)})
    updated = report.model_copy(update={"data": data})

    view = build_html_view(updated)

    assert view.disks[0].purpose == localized
    assert updated.data.disks[0].purpose.value == purpose.value


@pytest.mark.parametrize(
    ("kind", "status", "expected_name", "expected_status", "expected_message"),
    [
        (
            NetworkCheckKind.GATEWAY_REACHABILITY,
            NetworkCheckStatus.PASSED,
            "Доступность основного шлюза",
            "Успешно",
            "Основной шлюз доступен.",
        ),
        (
            NetworkCheckKind.GATEWAY_REACHABILITY,
            NetworkCheckStatus.FAILED,
            "Доступность основного шлюза",
            "Ошибка",
            "Основной шлюз не ответил на проверку доступности.",
        ),
        (
            NetworkCheckKind.GATEWAY_REACHABILITY,
            NetworkCheckStatus.SKIPPED,
            "Доступность основного шлюза",
            "Пропущено",
            "Проверка пропущена: активный путь IPv4 отсутствует.",
        ),
        (
            NetworkCheckKind.GATEWAY_REACHABILITY,
            NetworkCheckStatus.ERROR,
            "Доступность основного шлюза",
            "Недоступно",
            "Проверка основного шлюза недоступна.",
        ),
        (
            NetworkCheckKind.DNS_RESOLUTION,
            NetworkCheckStatus.PASSED,
            "Разрешение DNS-имени",
            "Успешно",
            "DNS-имя успешно разрешено.",
        ),
        (
            NetworkCheckKind.DNS_RESOLUTION,
            NetworkCheckStatus.FAILED,
            "Разрешение DNS-имени",
            "Ошибка",
            "\u041d\u0435 удалось разрешить DNS-имя.",
        ),
        (
            NetworkCheckKind.DNS_RESOLUTION,
            NetworkCheckStatus.SKIPPED,
            "Разрешение DNS-имени",
            "Пропущено",
            "Проверка пропущена: активный путь IPv4 отсутствует.",
        ),
        (
            NetworkCheckKind.DNS_RESOLUTION,
            NetworkCheckStatus.ERROR,
            "Разрешение DNS-имени",
            "Недоступно",
            "Проверка разрешения DNS-имени недоступна.",
        ),
    ],
)
def test_network_checks_are_localized_only_in_html(
    kind: NetworkCheckKind,
    status: NetworkCheckStatus,
    expected_name: str,
    expected_status: str,
    expected_message: str,
) -> None:
    report = build_report(MockCollector())
    check = NetworkCheckResult(
        kind=kind,
        status=status,
        target="example.com",
        duration_ms=1.25,
        message="Stable English JSON message.",
    )
    updated = report.model_copy(
        update={"profile": CollectionProfile.NETWORK, "network_checks": (check,)}
    )

    html = render_html(updated)

    assert expected_name in html
    assert expected_status in html
    assert expected_message in html
    assert "Stable English JSON message." not in html
    assert updated.network_checks[0].kind.value == kind.value
    assert updated.network_checks[0].status.value == status.value
    assert updated.network_checks[0].message == "Stable English JSON message."


def test_adapter_table_filters_empty_interface_and_marks_primary_route() -> None:
    report = build_report(MockCollector())
    template = report.data.network_adapters[0]
    primary = template.model_copy(
        update={"name": "Primary Ethernet", "interface_alias": "Ethernet", "interface_index": 7}
    )
    empty_up = template.model_copy(
        update={
            "name": "WAN Miniport (Empty)",
            "interface_alias": "WAN Empty",
            "interface_index": 8,
            "ip_addresses": (),
            "dns_servers": (),
            "gateways": (),
        }
    )
    vpn = template.model_copy(
        update={"name": "Active VPN Adapter", "interface_alias": "VPN", "interface_index": 9}
    )
    virtual = template.model_copy(
        update={
            "name": "VirtualBox Host-Only Ethernet Adapter",
            "interface_alias": "VirtualBox",
            "interface_index": 10,
        }
    )
    data = report.data.model_copy(update={"network_adapters": (primary, empty_up, vpn, virtual)})
    updated = report.model_copy(update={"data": data})

    view = build_html_view(updated)
    html = render_html(updated)

    assert [adapter.name for adapter in view.active_adapters] == [
        "Primary Ethernet",
        "Active VPN Adapter",
        "VirtualBox Host-Only Ethernet Adapter",
    ]
    assert view.active_adapters[0].row_class == "primary-route"
    assert view.active_adapters[0].route_label == "Основной маршрут"
    assert "WAN Miniport (Empty)" not in html
    assert "Active VPN Adapter" in html
    assert "VirtualBox Host-Only Ethernet Adapter" in html
    assert '<tr class="primary-route">' in html
    assert '<span class="route-marker">Основной маршрут</span>' in html


def test_html_table_styles_keep_technical_values_compact_and_scroll_locally() -> None:
    html = render_html(build_report(MockCollector()))

    assert "overflow-x: auto" in html
    assert "max-width: 100%" in html
    assert "white-space: nowrap" in html
    assert 'class="nowrap"' in html
    assert 'class="adapter-name"' in html
    assert 'class="adapter-alias"' in html
