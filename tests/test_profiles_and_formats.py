"""Tests for collection profiles and report-format selection."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from supportbundle.cli import app
from supportbundle.collectors.mock import MockCollector
from supportbundle.models import (
    CollectedData,
    CollectionProfile,
    NetworkCheckResult,
    ReportFormat,
)
from supportbundle.network_checks import MockNetworkChecker
from supportbundle.service import build_report

runner = CliRunner()


class CountingNetworkChecker(MockNetworkChecker):
    def __init__(self) -> None:
        self.calls = 0

    def check(self, data: CollectedData) -> tuple[NetworkCheckResult, ...]:
        self.calls += 1
        return super().check(data)


def test_collection_profile_values() -> None:
    assert [item.value for item in CollectionProfile] == ["basic", "network", "full"]
    assert CollectionProfile.BASIC.includes_network_checks is False
    assert CollectionProfile.NETWORK.includes_network_checks is True
    assert CollectionProfile.FULL.includes_network_checks is True


def test_report_format_values() -> None:
    assert [item.value for item in ReportFormat] == ["json", "html", "all"]


def test_basic_profile_is_default_and_does_not_run_active_checks() -> None:
    checker = CountingNetworkChecker()

    report = build_report(MockCollector(), network_checker=checker)

    assert report.profile is CollectionProfile.BASIC
    assert report.network_checks == ()
    assert checker.calls == 0


@pytest.mark.parametrize("profile", [CollectionProfile.NETWORK, CollectionProfile.FULL])
def test_network_and_full_profiles_share_the_network_check_layer(
    profile: CollectionProfile,
) -> None:
    checker = CountingNetworkChecker()

    report = build_report(MockCollector(), profile=profile, network_checker=checker)

    assert report.profile is profile
    assert len(report.network_checks) == 2
    assert checker.calls == 1


def test_cli_defaults_to_basic_profile_and_all_formats(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("supportbundle.cli.get_default_collector", MockCollector)
    output = tmp_path / "default"

    result = runner.invoke(app, ["collect", "--output", str(output)])

    document = json.loads((output / "summary.json").read_text("utf-8"))
    assert result.exit_code == 0
    assert document["profile"] == "basic"
    assert (output / "report.html").is_file()


@pytest.mark.parametrize("profile", list(CollectionProfile))
def test_cli_accepts_every_collection_profile(
    profile: CollectionProfile,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("supportbundle.cli.get_default_collector", MockCollector)
    monkeypatch.setattr(
        "supportbundle.service.get_default_network_checker",
        MockNetworkChecker,
    )
    output = tmp_path / profile.value

    result = runner.invoke(
        app,
        [
            "collect",
            "--output",
            str(output),
            "--profile",
            profile.value,
            "--format",
            "json",
        ],
    )

    document = json.loads((output / "summary.json").read_text("utf-8"))
    assert result.exit_code == 0
    assert document["profile"] == profile.value
    expected_check_count = 0 if profile is CollectionProfile.BASIC else 2
    assert len(document["network_checks"]) == expected_check_count


@pytest.mark.parametrize(
    ("report_format", "expected_files"),
    [
        (ReportFormat.JSON, {"summary.json"}),
        (ReportFormat.HTML, {"report.html"}),
        (ReportFormat.ALL, {"summary.json", "report.html"}),
    ],
)
def test_cli_writes_exactly_the_selected_report_formats(
    report_format: ReportFormat,
    expected_files: set[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("supportbundle.cli.get_default_collector", MockCollector)
    output = tmp_path / f"cli-{report_format.value}"

    result = runner.invoke(
        app,
        [
            "collect",
            "--output",
            str(output),
            "--format",
            report_format.value,
        ],
    )

    assert result.exit_code == 0
    assert {path.name for path in output.iterdir()} == expected_files
