"""CLI behavior when one of the requested exports fails."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from supportbundle.cli import app
from supportbundle.collectors.mock import MockCollector


def test_export_failure_returns_configuration_error_without_success_message(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_render(report: object) -> str:
        del report
        raise RuntimeError("simulated HTML render failure")

    monkeypatch.setattr("supportbundle.cli.get_default_collector", MockCollector)
    monkeypatch.setattr("supportbundle.reporting.render_html", fail_render)

    result = CliRunner().invoke(app, ["collect", "--output", str(tmp_path), "--format", "all"])

    assert result.exit_code == 10
    assert "Could not render HTML report: simulated HTML render failure" in result.stderr
    assert "Saved report:" not in result.stdout
