"""Application-level exceptions."""


class JobMatchError(Exception):
    """Base exception."""
    pass


class ParsingError(JobMatchError):
    """Resume parsing failed."""
    pass


class ScrapingError(JobMatchError):
    """Job scraping failed."""
    pass


class AIServiceError(JobMatchError):
    """AI API call failed."""
    pass
