"""Configuration-error tests for the CLI contract."""

from typer.testing import CliRunner

from supportbundle.cli import app


def test_collect_without_output_returns_configuration_error() -> None:
    result = CliRunner().invoke(app, ["collect"])

    assert result.exit_code == 10
    assert "--output is required" in result.stderr
