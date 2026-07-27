"""Atomic JSON report persistence."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from supportbundle.exceptions import ReportWriteError
from supportbundle.models import SupportBundleReport

REPORT_FILENAME = "summary.json"


def save_report(report: SupportBundleReport, output_directory: Path) -> Path:
    """Atomically save ``summary.json`` beneath the requested directory."""
    temporary_path: Path | None = None
    try:
        if output_directory.exists() and not output_directory.is_dir():
            raise ReportWriteError(f"Output path is not a directory: {output_directory}")
        output_directory.mkdir(parents=True, exist_ok=True)
        destination = output_directory / REPORT_FILENAME

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            prefix=".summary.",
            suffix=".tmp",
            dir=output_directory,
            delete=False,
        ) as stream:
            temporary_path = Path(stream.name)
            stream.write(report.model_dump_json(indent=2))
            stream.write("\n")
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
