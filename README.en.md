# SupportBundle

[Русская версия](README.md)

SupportBundle 0.2.0 is a local, read-only Windows diagnostic tool for technical
support engineers. It collects a validated system and network snapshot, applies
deterministic checks for common problems, and writes standalone JSON and HTML
reports. It does not change Windows settings and never uploads reports or telemetry.

## Requirements and installation

- Python 3.13;
- Windows 10/11 or Windows Server;
- Windows PowerShell 5.1 or PowerShell 7.

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -e ".[dev]"
```

Live Windows collection uses supported CIM and networking cmdlets. PowerShell is
started with an argument vector, `shell=False`, and explicit timeouts; `wmic.exe` is
never used. PowerShell 7 is preferred, with Windows PowerShell 5.1 as fallback.
Non-Windows development and CI use the bundled deterministic mock snapshot.

## Diagnostic profiles

`collect` supports three profiles through `--profile`:

| Profile | Behavior |
| --- | --- |
| `basic` | Default. Windows, memory, local disks, all adapters, the selected IPv4 default route, and deterministic diagnostics. No active network probes. |
| `network` | Everything in `basic`, plus bounded gateway reachability and DNS-resolution checks with status and duration. |
| `full` | Currently identical to `network`; it uses the same implementation and is reserved for future read-only extensions. |

The `network` and `full` profiles intentionally generate one ICMP gateway probe and a
DNS lookup for the reserved documentation target `example.com`. They do not perform
HTTP requests or transmit report contents.

```console
supportbundle collect --output reports/basic --profile basic
supportbundle collect --output reports/network --profile network
supportbundle collect --output reports/full --profile full
```

## Export formats

Choose outputs with `--format`:

| Format | Files |
| --- | --- |
| `json` | `summary.json` only |
| `html` | `report.html` only |
| `all` | Both files; this is the default |

```console
supportbundle collect --output reports/json --format json
supportbundle collect --output reports/html --format html
supportbundle collect --output reports/complete --profile network --format all
```

A default collection produces:

```text
reports/complete/
  summary.json
  report.html
```

Each output file is written to a temporary file, flushed, synchronized, and atomically
replaced. A failed requested export returns a configuration/output error and is not
reported as a successful complete export.

## HTML report

`report.html` is UTF-8 and fully standalone. Its CSS is embedded; it contains no
JavaScript, CDN references, external style sheets, external images, or complete copy
of the source JSON. Jinja2 automatic escaping prevents Windows, adapter, and diagnostic
values from injecting markup.

The report presents the overall status and counters, Windows and memory information,
disks, the active IPv4 path, active adapters, optional network-check results, findings,
recommendations, and a visually separate technical section. Empty sections and a
missing active route are rendered explicitly. Byte values use human-readable units and
percentages use one decimal place.

## Sanitization and sensitive data

Sanitization is enabled by default and is applied once before JSON or HTML rendering.
Both files therefore contain the same report-local replacements for computer names,
MAC/IP addresses, volume GUIDs, user paths, and volume labels.

```console
supportbundle collect --output reports/safe --format all --sanitize
```

`--no-sanitize` preserves real host and network identifiers in every requested output.
Use it only when required, and handle the resulting files under your organization's
support-data policy:

```console
supportbundle collect --output reports/raw --format all --no-sanitize
```

SupportBundle never uploads either report.

## Other commands and exit codes

```console
supportbundle version
supportbundle doctor
```

`doctor` performs the `basic` diagnostic path without writing files. Diagnostic exit
codes are `0` for OK, `1` for warnings without critical findings, and `2` for at least
one critical finding. Configuration and export errors use `10`; collection and
PowerShell errors use `20`.

## Report contract

`summary.json` is backed by strict Pydantic v2 models. Schema `1.1` contains:

- tool version, offset-aware collection time, source, selected profile, and sanitization flag;
- Windows, memory, classified disks, every adapter, and the selected active IPv4 path;
- diagnostic findings and recommendations;
- network-check results, targets, statuses, messages, and durations for `network/full`.

The base rules detect low memory, low disk space, unhealthy volumes, missing active
adapters, DNS/default-route problems, and APIPA addresses. Disk-space rules exclude EFI,
Recovery, hidden service, and unclassified volumes. Recommendations are informational;
SupportBundle never performs remediation.

## Development checks

```console
ruff check .
ruff format --check .
mypy
pytest
python -m build
```

GitHub Actions runs the checks on Windows and Ubuntu with Python 3.13.

## Project layout

```text
src/supportbundle/
  collectors/          safe process boundary and Windows/mock collection
  data/                deterministic non-Windows snapshot
  templates/           bundled standalone HTML template
  cli.py                Typer commands and options
  diagnostics.py        deterministic findings and counters
  html_report.py        Jinja2 rendering with automatic escaping
  html_view.py          prepared presentation data and formatting
  models.py             strict persisted Pydantic contracts
  network.py            active-route selection
  network_checks.py     opt-in bounded gateway and DNS probes
  reporting.py          atomic JSON/HTML export
  sanitization.py       stable report-local identifier masking
  service.py            profile-aware orchestration
```

## Scope

Version 0.2.0 has no GUI, web server, Docker runtime, Active Directory integration,
database, Windows Event Log collection, automatic fixes, ZIP creation, JavaScript, or
report upload. See [SECURITY.md](SECURITY.md) for security reporting guidance and
[CHANGELOG.md](CHANGELOG.md) for release notes.

## License

SupportBundle is released under the [MIT License](LICENSE).
