"""Tests for the public Typer commands."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from supportbundle import __version__
from supportbundle.cli import app
from supportbundle.collectors.mock import MockCollector
from supportbundle.exceptions import CollectionError

runner = CliRunner()


def _mock_collector() -> MockCollector:
    return MockCollector()


def test_version_command() -> None:
    result = runner.invoke(app, ["version"])

    assert result.exit_code == 0
    assert result.stdout.strip() == f"SupportBundle {__version__}"


def test_doctor_renders_unambiguous_ok_summary(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("supportbundle.cli.get_default_collector", _mock_collector)

    result = runner.invoke(app, ["doctor"])

    assert result.exit_code == 0
    assert "Status: OK" in result.stdout
    assert "Critical: 0" in result.stdout
    assert "Warnings: 0" in result.stdout
    assert "Passed:" in result.stdout


def test_collect_sanitizes_by_default(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("supportbundle.cli.get_default_collector", _mock_collector)
    output = tmp_path / "bundle"

    result = runner.invoke(app, ["collect", "--output", str(output)])

    destination = output / "summary.json"
    assert result.exit_code == 0
    document = json.loads(destination.read_text("utf-8"))
    assert document["sanitized"] is True
    assert document["data"]["windows"]["computer_name"] == "COMPUTER-01"
    assert document["data"]["network_adapters"][0]["mac_address"] == "MAC-01"
    assert str(destination) in result.stdout


def test_collect_no_sanitize_preserves_original_values(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("supportbundle.cli.get_default_collector", _mock_collector)
    output = tmp_path / "raw bundle"

    result = runner.invoke(
        app,
        ["collect", "--output", str(output), "--no-sanitize"],
    )

    document = json.loads((output / "summary.json").read_text("utf-8"))
    assert result.exit_code == 0
    assert document["sanitized"] is False
    assert document["data"]["windows"]["computer_name"] == "SUPPORT-TEST"


def test_collect_reports_expected_collection_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_factory() -> MockCollector:
        raise CollectionError("deliberate test failure")

    monkeypatch.setattr("supportbundle.cli.get_default_collector", fail_factory)

    result = runner.invoke(app, ["collect", "--output", str(tmp_path)])

    assert result.exit_code == 20
    assert "deliberate test failure" in result.stderr
