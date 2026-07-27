"""Domain exceptions raised by SupportBundle."""


class SupportBundleError(Exception):
    """Base class for expected SupportBundle failures."""


class ConfigurationError(SupportBundleError):
    """Raised when command configuration or output settings are invalid."""


class CollectionError(SupportBundleError):
    """Raised when diagnostic information cannot be collected safely."""


class ReportWriteError(ConfigurationError):
    """Raised when a report cannot be persisted to the configured output."""
