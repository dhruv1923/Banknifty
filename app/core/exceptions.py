class ResearchPlatformError(Exception):
    """Base exception for all research platform errors."""
    pass

class LookAheadError(ResearchPlatformError):
    """Raised when an observation uses information dated after the prediction date."""
    pass

class SurvivorshipError(ResearchPlatformError):
    """Raised when constituent history contains survivorship bias violations."""
    pass

class DataQualityError(ResearchPlatformError):
    """Raised when input data fails quality control validations."""
    pass

class DataProviderError(ResearchPlatformError):
    """Raised when a data ingestion provider fails to fetch or parse source data."""
    pass

class EconometricError(ResearchPlatformError):
    """Raised when regression modeling or statistical tests fail to converge or execute."""
    pass

class AuthenticityViolationError(ResearchPlatformError):
    """Raised when fixture and genuine datasets mix, or data fails authenticity/provenance checks."""
    pass
