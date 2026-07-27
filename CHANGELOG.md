# Changelog

All notable changes to SupportBundle are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and releases use
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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
