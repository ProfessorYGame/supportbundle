# Contributor instructions

These instructions apply to the entire repository.

## Safety invariants

- Keep SupportBundle read-only: collectors may inspect state but must not modify Windows
  settings, services, registry values, routes, adapters, firewall rules, or files outside
  the explicitly requested report directory.
- Do not add remediation, telemetry, uploads, analytics, or implicit network access.
- Do not invoke `wmic.exe`.
- Start external commands with an argument sequence and `shell=False`.
- Give every external process an explicit positive timeout and translate process failures
  into a domain error without exposing a traceback through the CLI.
- Prefer CIM and supported PowerShell cmdlets for Windows data collection.

## Engineering conventions

- Support Python 3.13 and keep the `src` package layout.
- Use strict Pydantic v2 models for every persisted field.
- Keep process execution behind `CommandRunner` and system collection behind `Collector`
  so tests never require a real Windows host.
- Keep the bundled mock snapshot valid and deterministic for non-Windows development.
- Preserve the versioned `summary.json` contract or document deliberate schema changes.
- Add unit tests for behavior changes. Tests must be reliable on Windows and Ubuntu.
- Before handing off changes, run `ruff check .`, `mypy`, and `pytest`.

## Scope boundaries

The 0.1.x line is a local CLI. Do not introduce a web interface, Docker, Active
Directory integration, a database, automatic repair, or outbound data transfer unless
the project scope is explicitly changed by its owner.
