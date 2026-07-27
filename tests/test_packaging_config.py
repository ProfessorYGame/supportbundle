"""Regression tests for distributable contents, entry point, and CI matrix."""

from __future__ import annotations

import tomllib
from pathlib import Path

PROJECT_ROOT = Path(__file__).parents[1]


def _pyproject() -> dict[str, object]:
    return tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text("utf-8"))


def test_sdist_uses_an_explicit_allowlist_without_diagnostic_reports() -> None:
    configuration = _pyproject()
    tool = configuration["tool"]
    assert isinstance(tool, dict)
    hatch = tool["hatch"]
    assert isinstance(hatch, dict)
    build = hatch["build"]
    assert isinstance(build, dict)
    targets = build["targets"]
    assert isinstance(targets, dict)
    sdist = targets["sdist"]
    assert isinstance(sdist, dict)
    included = sdist["include"]
    assert isinstance(included, list)

    assert "/src" in included
    assert "/tests" in included
    assert all("report" not in entry.casefold() for entry in included)


def test_diagnostic_output_is_ignored_by_git() -> None:
    ignored = (PROJECT_ROOT / ".gitignore").read_text("utf-8").splitlines()

    assert "reports/" in ignored
    assert "summary.json" in ignored


def test_console_script_entry_point_is_declared() -> None:
    configuration = _pyproject()
    project = configuration["project"]
    assert isinstance(project, dict)
    scripts = project["scripts"]
    assert isinstance(scripts, dict)

    assert scripts["supportbundle"] == "supportbundle.cli:app"


def test_ci_covers_python_313_on_windows_and_ubuntu() -> None:
    workflow = (PROJECT_ROOT / ".github" / "workflows" / "ci.yml").read_text("utf-8")

    assert "windows-latest" in workflow
    assert "ubuntu-latest" in workflow
    assert 'python-version: "3.13"' in workflow
    assert "ruff check ." in workflow
    assert "ruff format --check ." in workflow
    assert "mypy" in workflow
    assert "pytest" in workflow
