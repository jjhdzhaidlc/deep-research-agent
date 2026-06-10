"""Domain exceptions for the deep-research-agent."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class StructuredError:
    """BR-017: Three-part error format (what/cause/fix)."""

    what: str
    cause: str
    fix: str

    def __str__(self) -> str:
        return f"Error: {self.what}\nCause: {self.cause}\nFix: {self.fix}"


class DeepResearchError(Exception):
    """Base exception for all deep-research-agent errors."""

    def __init__(self, message: str, structured: Optional[StructuredError] = None):
        super().__init__(message)
        self.structured = structured


class WebResearchError(DeepResearchError):
    """Error from web research operations (CMP-003)."""

    pass


class SynthesisError(DeepResearchError):
    """Error from synthesis operations (CMP-004)."""

    pass


class ReportGenerationError(DeepResearchError):
    """Error from report generation operations (CMP-005)."""

    pass


class ConfigurationError(DeepResearchError):
    """Error from configuration operations (CMP-006)."""

    pass


class ConfigNotInitializedError(ConfigurationError):
    """Configuration accessed before validation (API-009 guard)."""

    pass


class InvalidQueryError(DeepResearchError):
    """User query fails validation (BR-003)."""

    pass
