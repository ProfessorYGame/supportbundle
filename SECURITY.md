# Security policy

## Supported versions

Security fixes are provided for the latest released 0.1.x version.

## Reporting a vulnerability

Please do not disclose a suspected vulnerability in a public issue. Use the repository's
private vulnerability-reporting feature when it is available. If it is not available,
contact the repository owner privately before sharing reproduction details or diagnostic
reports.

Include the affected SupportBundle version, Windows and Python versions, impact, and the
smallest safe reproduction. Remove hostnames, addresses, credentials, tokens, and other
organization-specific data unless they are essential to the report.

## Data and privilege model

SupportBundle is designed to read local diagnostic state and write only the requested
`summary.json`. It does not require administrative privileges for its normal workflow,
does not alter operating-system configuration, and does not transmit reports. `collect`
masks stable host identifiers by default. Reports created with `--no-sanitize` contain
raw inventory and network metadata and must be stored and shared as sensitive support
data under your organization's security policy.
