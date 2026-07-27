"""Stable process exit codes for SupportBundle commands."""

from enum import IntEnum


class ExitCode(IntEnum):
    """Public CLI exit-code contract."""

    OK = 0
    WARNING = 1
    CRITICAL = 2
    CONFIGURATION_ERROR = 10
    COLLECTION_ERROR = 20
