"""Secure rendering of the standalone SupportBundle HTML report."""

from __future__ import annotations

from dataclasses import asdict
from importlib.resources import files

from jinja2 import Environment, StrictUndefined, TemplateError, select_autoescape

from supportbundle.exceptions import ReportWriteError
from supportbundle.html_view import build_html_view
from supportbundle.models import SupportBundleReport

TEMPLATE_RESOURCE = "report.html.j2"


def render_html(report: SupportBundleReport) -> str:
    """Render a report with automatic escaping and no external resources."""
    try:
        source = files("supportbundle.templates").joinpath(TEMPLATE_RESOURCE).read_text("utf-8")
        environment = Environment(
            autoescape=select_autoescape(
                enabled_extensions=("html", "htm", "xml"),
                default_for_string=True,
                default=True,
            ),
            undefined=StrictUndefined,
        )
        template = environment.from_string(source)
        return template.render(report=asdict(build_html_view(report)))
    except (OSError, TemplateError) as exc:
        raise ReportWriteError(f"Could not render HTML report: {exc}") from exc
