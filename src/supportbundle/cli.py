"""Typer command-line interface."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from supportbundle import __version__
from supportbundle.collectors import get_default_collector
from supportbundle.diagnostics import DiagnosticCounts, summarize
from supportbundle.exceptions import CollectionError, ConfigurationError
from supportbundle.exit_codes import ExitCode
from supportbundle.models import SupportBundleReport
from supportbundle.reporting import save_report
from supportbundle.sanitization import sanitize_report
from supportbundle.service import build_report

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Collect and analyze read-only Windows diagnostics.",
)


@app.command()
def version() -> None:
    """Print the installed SupportBundle version."""
    typer.echo(f"SupportBundle {__version__}")


@app.command()
def doctor() -> None:
    """Collect a snapshot and report common system and network problems."""
    try:
        report = build_report(get_default_collector())
    except ConfigurationError as exc:
        typer.echo(f"Doctor configuration failed: {exc}", err=True)
        raise typer.Exit(code=ExitCode.CONFIGURATION_ERROR) from exc
    except CollectionError as exc:
        typer.echo(f"Doctor failed: {exc}", err=True)
        raise typer.Exit(code=ExitCode.COLLECTION_ERROR) from exc

    typer.echo(f"SupportBundle {report.tool_version}")
    typer.echo(f"Computer: {report.data.windows.computer_name}")
    counts = summarize(report.data, report.diagnostics)
    _render_doctor_summary(report, counts)
    exit_code = _diagnostic_exit_code(counts)
    if exit_code is not ExitCode.OK:
        raise typer.Exit(code=exit_code)


@app.command()
def collect(
    output: Annotated[
        Path | None,
        typer.Option(
            "--output",
            "-o",
            help="Directory in which summary.json will be written.",
            file_okay=True,
            dir_okay=True,
            resolve_path=True,
        ),
    ] = None,
    sanitize: Annotated[
        bool,
        typer.Option(
            "--sanitize/--no-sanitize",
            help="Mask stable host identifiers in the saved report.",
        ),
    ] = True,
) -> None:
    """Collect, analyze, and save a diagnostic snapshot as JSON."""
    if output is None:
        typer.echo("Collection configuration failed: --output is required", err=True)
        raise typer.Exit(code=ExitCode.CONFIGURATION_ERROR)
    try:
        report = build_report(get_default_collector())
    except CollectionError as exc:
        typer.echo(f"Collection failed: {exc}", err=True)
        raise typer.Exit(code=ExitCode.COLLECTION_ERROR) from exc

    report_to_save = sanitize_report(report) if sanitize else report
    try:
        destination = save_report(report_to_save, output)
    except ConfigurationError as exc:
        typer.echo(f"Collection configuration failed: {exc}", err=True)
        raise typer.Exit(code=ExitCode.CONFIGURATION_ERROR) from exc

    typer.echo(f"Saved report: {destination}")
    counts = summarize(report.data, report.diagnostics)
    exit_code = _diagnostic_exit_code(counts)
    if exit_code is not ExitCode.OK:
        raise typer.Exit(code=exit_code)


def _render_doctor_summary(report: SupportBundleReport, counts: DiagnosticCounts) -> None:
    typer.echo(f"Status: {counts.status}")
    typer.echo(f"Critical: {counts.critical}")
    typer.echo(f"Warnings: {counts.warnings}")
    typer.echo(f"Passed: {counts.passed}")
    for finding in report.diagnostics:
        typer.echo(f"[{finding.severity.value.upper()}] {finding.code}: {finding.message}")


def _diagnostic_exit_code(counts: DiagnosticCounts) -> ExitCode:
    if counts.critical:
        return ExitCode.CRITICAL
    if counts.warnings:
        return ExitCode.WARNING
    return ExitCode.OK
