"""Unit tests for the shared resilience utility (retry with backoff)."""

import asyncio
from unittest.mock import AsyncMock, patch

import pytest

from deep_research_agent.domain.resilience import retry_with_backoff


class TestRetryWithBackoff:
    """Tests for retry_with_backoff utility."""

    @pytest.mark.asyncio
    async def test_succeeds_on_first_attempt(self):
        """No retries needed when operation succeeds immediately."""
        op = AsyncMock(return_value="success")
        result = await retry_with_backoff(op, max_retries=2)
        assert result == "success"
        assert op.call_count == 1

    @pytest.mark.asyncio
    async def test_retries_on_failure_then_succeeds(self):
        """Retries and eventually succeeds."""
        op = AsyncMock(side_effect=[ValueError("fail"), ValueError("fail"), "success"])
        with patch("asyncio.sleep", new_callable=AsyncMock):
            result = await retry_with_backoff(
                op, max_retries=2, base_delay_seconds=0.01
            )
        assert result == "success"
        assert op.call_count == 3

    @pytest.mark.asyncio
    async def test_raises_after_all_retries_exhausted(self):
        """Raises the last exception after all retries fail."""
        op = AsyncMock(side_effect=ValueError("persistent failure"))
        with patch("asyncio.sleep", new_callable=AsyncMock):
            with pytest.raises(ValueError, match="persistent failure"):
                await retry_with_backoff(
                    op, max_retries=2, base_delay_seconds=0.01
                )
        assert op.call_count == 3  # 1 initial + 2 retries

    @pytest.mark.asyncio
    async def test_only_retries_specified_exceptions(self):
        """Non-retryable exceptions are raised immediately."""
        op = AsyncMock(side_effect=TypeError("not retryable"))
        with pytest.raises(TypeError, match="not retryable"):
            await retry_with_backoff(
                op,
                max_retries=2,
                retryable_exceptions=(ValueError,),
            )
        assert op.call_count == 1  # No retries for TypeError

    @pytest.mark.asyncio
    async def test_exponential_backoff_delays(self):
        """Verify delay increases exponentially."""
        op = AsyncMock(side_effect=[ValueError("1"), ValueError("2"), "ok"])
        sleep_calls = []

        async def mock_sleep(seconds):
            sleep_calls.append(seconds)

        with patch("asyncio.sleep", side_effect=mock_sleep):
            await retry_with_backoff(
                op, max_retries=2, base_delay_seconds=1.0, backoff_factor=2.0
            )

        assert len(sleep_calls) == 2
        assert sleep_calls[0] == 1.0  # First retry: base delay
        assert sleep_calls[1] == 2.0  # Second retry: base * factor

    @pytest.mark.asyncio
    async def test_zero_retries_no_retry(self):
        """With max_retries=0, fails immediately."""
        op = AsyncMock(side_effect=ValueError("fail"))
        with pytest.raises(ValueError):
            await retry_with_backoff(op, max_retries=0)
        assert op.call_count == 1
