"""Atomic JSON and standalone HTML report persistence."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from supportbundle.exceptions import ReportWriteError
from supportbundle.html_report import render_html
from supportbundle.models import ReportFormat, SupportBundleReport

REPORT_FILENAME = "summary.json"
HTML_REPORT_FILENAME = "report.html"


def save_report(report: SupportBundleReport, output_directory: Path) -> Path:
    """Atomically save ``summary.json`` beneath the requested directory."""
    content = f"{report.model_dump_json(indent=2)}\n"
    return _atomic_write_text(
        output_directory,
        REPORT_FILENAME,
        temporary_prefix=".summary.",
        content=content,
    )


def save_html_report(report: SupportBundleReport, output_directory: Path) -> Path:
    """Render and atomically save ``report.html``."""
    try:
        content = render_html(report)
    except ReportWriteError:
        raise
    except Exception as exc:
        raise ReportWriteError(f"Could not render HTML report: {exc}") from exc
    if not content.endswith("\n"):
        content += "\n"
    return _atomic_write_text(
        output_directory,
        HTML_REPORT_FILENAME,
        temporary_prefix=".report.",
        content=content,
    )


def export_report(
    report: SupportBundleReport,
    output_directory: Path,
    report_format: ReportFormat,
) -> tuple[Path, ...]:
    """Write exactly the requested report formats and return their paths."""
    destinations: list[Path] = []
    if report_format in {ReportFormat.JSON, ReportFormat.ALL}:
        destinations.append(save_report(report, output_directory))
    if report_format in {ReportFormat.HTML, ReportFormat.ALL}:
        destinations.append(save_html_report(report, output_directory))
    return tuple(destinations)


def _atomic_write_text(
    output_directory: Path,
    filename: str,
    *,
    temporary_prefix: str,
    content: str,
) -> Path:
    """Atomically persist one UTF-8 text file and remove temporary data on failure."""
    temporary_path: Path | None = None
    try:
        if output_directory.exists() and not output_directory.is_dir():
            raise ReportWriteError(f"Output path is not a directory: {output_directory}")
        output_directory.mkdir(parents=True, exist_ok=True)
        destination = output_directory / filename

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            prefix=temporary_prefix,
            suffix=".tmp",
            dir=output_directory,
            delete=False,
        ) as stream:
            temporary_path = Path(stream.name)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())

        os.replace(temporary_path, destination)
        return destination
    except ReportWriteError:
        raise
    except OSError as exc:
        raise ReportWriteError(f"Could not write report to {output_directory}: {exc}") from exc
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
