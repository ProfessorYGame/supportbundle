# SupportBundle

SupportBundle 0.1.0 is a local, read-only Windows diagnostic tool for technical
support engineers. It collects a validated system and network snapshot, applies
deterministic checks for common problems, and writes the result to JSON. It does
not change operating-system settings and never sends data over the network.

## What it collects

- Windows product, version, build, architecture, computer name, and last boot time;
- total, available, and used physical memory;
- fixed-volume capacity, free space, file system, and health state;
- network adapters, link state, MAC address, and link speed;
- IPv4 and IPv6 addresses, prefix lengths, DNS servers, and default gateways.

Live Windows collection uses `Get-CimInstance`, `Get-Volume`, `Get-NetAdapter`, and
`Get-NetIPConfiguration`. The PowerShell process is started with an argument vector,
never through a command shell, and always has a 30-second timeout. The legacy
`wmic.exe` utility is not used. On Windows, SupportBundle prefers PowerShell 7
(`pwsh.exe`) when it is installed and otherwise falls back to the inbox Windows
PowerShell 5.1 (`powershell.exe`). A missing PowerShell is reported as a collection
error with exit code 20.

## Requirements and installation

- Python 3.13;
- Windows 10/11 or Windows Server with PowerShell and the standard networking cmdlets.

For development, create an isolated environment and install the package with its
quality tools:

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -e ".[dev]"
```

On Linux, use `python3.13 -m venv .venv` and `.venv/bin/python`. Linux is supported
for development and CI: collection there deliberately uses the bundled mock Windows
snapshot, so no Windows command is emulated or executed.

## CLI

Show the installed version:

```console
supportbundle version
```

Collect a snapshot and display diagnostic findings without writing a file:

```console
supportbundle doctor
```

Collect, analyze, and atomically save `<PATH>/summary.json`:

```console
supportbundle collect --output PATH
```

Collection sanitizes stable host identifiers by default. Raw values require an explicit
opt-out:

```console
supportbundle collect --output PATH --no-sanitize
```

Both `doctor` and `collect` use the same diagnostic exit codes: 0 for OK, 1 for warnings
without critical findings, and 2 when at least one critical finding exists. Configuration
or output errors use 10; collection and PowerShell errors use 20.

## Report format

`summary.json` is UTF-8 JSON backed by strict Pydantic v2 models. Its top-level fields
are:

- `schema_version`: currently `1.0`;
- `tool_version`: the SupportBundle version;
- `collected_at`: an offset-aware ISO 8601 timestamp;
- `source`: `windows` for a live snapshot or `mock` off Windows;
- `sanitized`: whether stable host identifiers were masked before writing;
- `data`: Windows, classified volumes, all adapters, and the selected active IPv4 path;
- `diagnostics`: findings with a stable code, severity, message, and recommendation.

The initial rules detect critically low or low memory, low disk space, unhealthy
volumes, absence of active adapters, missing DNS/default gateways, and APIPA
(`169.254.0.0/16`) addresses. Free-space checks exclude EFI, Recovery, hidden service,
and unclassified volumes. They cover the Windows system volume, lettered volumes, and
mounted file-system volumes of at least 2 GiB. Recommendations are informational;
SupportBundle does not perform remediation.

The active IPv4 path is selected from active `0.0.0.0/0` routes by the lowest
`RouteMetric + InterfaceMetric`. Disconnected, Not Present, loopback, APIPA-only, and
adapters without a default route cannot be selected.

Sanitized reports replace the computer name, MAC/IP addresses, volume GUIDs, user mount
paths, and volume labels with stable report-local tokens. `--no-sanitize` reports retain
sensitive inventory and network metadata and must be handled under your organization's
support-data policy.

## Development checks

Run the same checks used by GitHub Actions:

```console
ruff check .
ruff format --check .
mypy src
pytest
python -m build
```

GitHub Actions runs all three checks on current Windows and Ubuntu runners with
Python 3.13.

## Project layout

```text
src/supportbundle/
  collectors/        process boundary, live Windows collector, and mock collector
  data/               deterministic cross-platform mock snapshot
  cli.py              Typer commands
  diagnostics.py      read-only diagnostic rules
  models.py           strict Pydantic data contracts
  network.py          deterministic active-route selection
  reporting.py        atomic summary.json persistence
  sanitization.py     stable report-local identifier masking
  service.py          collection and analysis orchestration
tests/                unit tests for models, collectors, diagnostics, and CLI
```

## Scope

Version 0.1.0 intentionally has no web UI, Docker runtime, Active Directory support,
database, automatic fixes, or network upload. See [SECURITY.md](SECURITY.md) for
security reporting guidance and [CHANGELOG.md](CHANGELOG.md) for release notes.

## License

SupportBundle is released under the [MIT License](LICENSE).
