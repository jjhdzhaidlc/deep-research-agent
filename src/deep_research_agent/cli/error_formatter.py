"""Error formatting utilities (BR-017).

All user-facing errors follow the three-part format:
- What: What went wrong
- Cause: Why it happened
- Fix: How to resolve it
"""

from __future__ import annotations

from ..domain.entities import ConfigValidationResult, ErrorMessage
from ..domain.exceptions import (
    ConfigurationError,
    DeepResearchError,
    InvalidQueryError,
    StructuredError,
    WebResearchError,
    SynthesisError,
    ReportGenerationError,
)


def format_error(error: Exception) -> str:
    """Format any exception into the BR-017 three-part format.

    Returns a multi-line string: what / cause / fix.
    """
    if isinstance(error, DeepResearchError) and error.structured:
        return _format_structured(error.structured)

    if isinstance(error, InvalidQueryError):
        return _format_structured(StructuredError(
            what="Invalid query",
            cause=str(error),
            fix="Enter a query with at least 2 non-whitespace characters.",
        ))

    if isinstance(error, ConfigurationError):
        return _format_structured(StructuredError(
            what="Configuration error",
            cause=str(error),
            fix="Check your environment variables and configuration file.",
        ))

    if isinstance(error, WebResearchError):
        return _format_structured(StructuredError(
            what="Web research failed",
            cause=str(error),
            fix="Check your TAVILY_API_KEY and network connection.",
        ))

    if isinstance(error, SynthesisError):
        return _format_structured(StructuredError(
            what="Synthesis failed",
            cause=str(error),
            fix="Check AWS credentials and Bedrock model access.",
        ))

    if isinstance(error, ReportGenerationError):
        return _format_structured(StructuredError(
            what="Report generation failed",
            cause=str(error),
            fix="Check write permissions to the output directory.",
        ))

    # Fallback for unknown exceptions
    return _format_structured(StructuredError(
        what="Unexpected error",
        cause=str(error) or type(error).__name__,
        fix="Please report this issue if it persists.",
    ))


def format_validation_errors(result: ConfigValidationResult) -> str:
    """Format config validation errors for CLI display.

    Args:
        result: ConfigValidationResult with errors to display.

    Returns:
        Multi-line formatted error string.
    """
    lines: list[str] = []
    lines.append("Configuration validation failed:")
    lines.append("")

    for i, err in enumerate(result.error_messages, 1):
        lines.append(f"  {i}. {err.what}")
        lines.append(f"     Cause: {err.cause}")
        lines.append(f"     Fix:   {err.fix}")
        lines.append("")

    return "\n".join(lines)


def format_error_message(msg: ErrorMessage) -> str:
    """Format a single ErrorMessage entity."""
    return _format_structured(StructuredError(
        what=msg.what,
        cause=msg.cause,
        fix=msg.fix,
    ))


def _format_structured(error: StructuredError) -> str:
    """Format a StructuredError into display text."""
    return f"Error: {error.what}\nCause: {error.cause}\nFix:   {error.fix}"
