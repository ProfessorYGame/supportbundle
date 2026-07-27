# Changelog

All notable changes to SupportBundle are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and releases use
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.0] - 2026-07-27

### Added

- `basic`, `network`, and extensible `full` collection profiles.
- Bounded, testable gateway-reachability and DNS-resolution checks with durations.
- `json`, `html`, and default `all` report-format selection.
- Standalone, automatically escaped Jinja2 HTML report with embedded CSS.
- Presentation view model with human-readable sizes, dates, percentages, and counters.
- Atomic `report.html` persistence and format-specific export tests.

### Changed

- Report schema advanced to `1.1` with selected profile and network-check results.
- Sanitization now feeds both JSON and HTML from the same masked report object.
- Project version advanced to 0.2.0 and Jinja2 became a runtime dependency.
## [0.1.0] - 2026-07-27

### Added

- Python 3.13 `src`-layout package and Typer CLI.
- `version`, `doctor`, and `collect --output PATH` commands.
- Strict Pydantic v2 models for Windows, memory, disks, adapters, IP addresses, DNS
  servers, gateways, diagnostic findings, and the versioned JSON report.
- Read-only PowerShell/CIM collector with bounded process execution.
- Deterministic non-Windows mock collector.
- Rules for common memory, classified-volume, and active-network-path conditions.
- Default-on deterministic sanitization with an explicit `--no-sanitize` opt-out.
- Stable diagnostic, configuration, and collection exit codes.
- Atomic `summary.json` persistence.
- Unit tests and Windows/Ubuntu CI for Ruff, mypy, and pytest.

[0.1.0]: https://github.com/ProfessorYGame/supportbundle/releases/tag/v0.1.0
