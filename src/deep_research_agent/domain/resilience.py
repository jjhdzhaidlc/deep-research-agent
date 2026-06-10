"""Shared resilience utility — retry with exponential backoff.

Used by CMP-003 (BR-012) and CMP-004 (BR-013).
"""

from __future__ import annotations

import asyncio
import logging
from typing import Awaitable, Callable, TypeVar

from .exceptions import DeepResearchError, StructuredError

logger = logging.getLogger(__name__)

T = TypeVar("T")


async def retry_with_backoff(
    operation: Callable[[], Awaitable[T]],
    max_retries: int = 2,
    base_delay_seconds: float = 1.0,
    backoff_factor: float = 2.0,
    retryable_exceptions: tuple[type[Exception], ...] = (Exception,),
    operation_name: str = "operation",
) -> T:
    """Execute an async operation with exponential backoff retry.

    BR-012: Tavily retries — 2 attempts, exponential backoff (1s, 2s).
    BR-013: Bedrock retries — 2 attempts, exponential backoff (1s, 2s).

    Args:
        operation: Async callable to execute.
        max_retries: Maximum number of retry attempts (default 2).
        base_delay_seconds: Initial delay before first retry (default 1s).
        backoff_factor: Multiplier for delay between retries (default 2x).
        retryable_exceptions: Exception types that trigger a retry.
        operation_name: Name for logging purposes.

    Returns:
        The result of the successful operation.

    Raises:
        The last exception if all retries are exhausted.
    """
    last_exception: Exception | None = None
    delay = base_delay_seconds

    for attempt in range(1 + max_retries):
        try:
            return await operation()
        except retryable_exceptions as e:
            last_exception = e
            if attempt < max_retries:
                logger.warning(
                    f"{operation_name}: attempt {attempt + 1} failed ({type(e).__name__}: {e}). "
                    f"Retrying in {delay:.1f}s..."
                )
                await asyncio.sleep(delay)
                delay *= backoff_factor
            else:
                logger.error(
                    f"{operation_name}: all {max_retries + 1} attempts failed. "
                    f"Last error: {type(e).__name__}: {e}"
                )

    # Should never reach here, but for type safety
    assert last_exception is not None
    raise last_exception
