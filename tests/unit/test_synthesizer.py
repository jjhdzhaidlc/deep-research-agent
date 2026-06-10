"""Unit tests for Synthesizer component (CMP-004)."""

import pytest

from deep_research_agent.domain.entities import SynthesisResult
from deep_research_agent.domain.exceptions import SynthesisError
from deep_research_agent.synthesizer.in_memory import InMemorySynthesizer
from deep_research_agent.synthesizer.token_budget import (
    calculate_budget,
    estimate_tokens,
    fits_within_budget,
    truncate_by_relevance,
)


class TestTokenBudget:
    """Tests for token budget calculation utilities (BR-006)."""

    def test_estimate_tokens_basic(self):
        """Token estimation uses ~4 chars per token."""
        assert estimate_tokens("hello world") == 2  # 11 chars / 4 ≈ 2
        assert estimate_tokens("") == 1  # minimum 1

    def test_estimate_tokens_longer_text(self):
        """Longer text produces proportionally more tokens."""
        text = "a" * 400
        assert estimate_tokens(text) == 100

    def test_calculate_budget_default(self):
        """Default 80% budget for 200k window."""
        budget = calculate_budget(200_000)
        assert budget == 160_000

    def test_calculate_budget_custom(self):
        """Custom budget percentage."""
        budget = calculate_budget(100_000, 0.5)
        assert budget == 50_000

    def test_fits_within_budget_true(self):
        """Content within budget returns True."""
        assert fits_within_budget(100_000, 200_000, 0.8) is True

    def test_fits_within_budget_false(self):
        """Content exceeding budget returns False."""
        assert fits_within_budget(170_000, 200_000, 0.8) is False

    def test_fits_within_budget_exactly(self):
        """Content exactly at budget returns True."""
        assert fits_within_budget(160_000, 200_000, 0.8) is True


class TestTruncateByRelevance:
    """Tests for content truncation by relevance (BR-006)."""

    def test_no_truncation_needed(self):
        """All items fit within budget."""
        items = [
            {"source_url": "a.com", "content": "short", "relevance_score": 0.9},
            {"source_url": "b.com", "content": "also short", "relevance_score": 0.8},
        ]
        result = truncate_by_relevance(items, max_tokens=1000)
        assert len(result) == 2

    def test_truncation_drops_low_relevance(self):
        """Low-relevance items dropped first."""
        items = [
            {"source_url": "low.com", "content": "x" * 400, "relevance_score": 0.3},
            {"source_url": "high.com", "content": "y" * 400, "relevance_score": 0.9},
            {"source_url": "mid.com", "content": "z" * 400, "relevance_score": 0.6},
        ]
        # Budget allows ~200 tokens = ~800 chars worth
        result = truncate_by_relevance(items, max_tokens=200)
        # Should include highest relevance first
        assert result[0]["source_url"] == "high.com"

    def test_reserved_tokens_reduces_budget(self):
        """Reserved tokens reduce available budget."""
        items = [
            {"source_url": "a.com", "content": "x" * 800, "relevance_score": 0.9},
        ]
        # max_tokens=200, reserved=200 → 0 available
        result = truncate_by_relevance(items, max_tokens=200, reserved_tokens=200)
        assert len(result) == 0

    def test_empty_input(self):
        """Empty input returns empty list."""
        result = truncate_by_relevance([], max_tokens=1000)
        assert result == []


class TestInMemorySynthesizer:
    """Tests for the in-memory synthesizer test double."""

    @pytest.mark.asyncio
    async def test_default_response(self):
        """Returns default synthesized findings."""
        synth = InMemorySynthesizer()
        result = await synth.synthesize(
            raw_content=[{"source_url": "https://example.com", "content": "Test content", "relevance_score": 0.8}],
            prior_context_summary=None,
            original_query="test query",
            subtopics=["topic1"],
            model_id="test-model",
        )
        assert isinstance(result, SynthesisResult)
        assert result.findings == "Synthesized findings from test double."
        assert result.context_summary == "Compressed test context."

    @pytest.mark.asyncio
    async def test_pre_configured_responses(self):
        """Returns pre-configured responses in order."""
        synth = InMemorySynthesizer()
        synth.responses = [
            SynthesisResult(
                findings="First synthesis",
                identified_gaps=["gap1"],
                context_summary="Context 1",
                sources_used=["https://a.com"],
                token_count=100,
            ),
            SynthesisResult(
                findings="Second synthesis",
                identified_gaps=[],
                context_summary="Context 2",
                sources_used=["https://b.com"],
                token_count=150,
            ),
        ]

        result1 = await synth.synthesize(
            raw_content=[], prior_context_summary=None,
            original_query="q", subtopics=["t"], model_id="m",
        )
        result2 = await synth.synthesize(
            raw_content=[], prior_context_summary="prior",
            original_query="q", subtopics=["t"], model_id="m",
        )

        assert result1.findings == "First synthesis"
        assert result1.identified_gaps == ["gap1"]
        assert result2.findings == "Second synthesis"
        assert result2.identified_gaps == []

    @pytest.mark.asyncio
    async def test_calls_recorded(self):
        """All synthesis calls are recorded."""
        synth = InMemorySynthesizer()
        await synth.synthesize(
            raw_content=[{"source_url": "u", "content": "c", "relevance_score": 0.5}],
            prior_context_summary="prior context",
            original_query="my query",
            subtopics=["sub1", "sub2"],
            model_id="claude-v2",
            max_tokens=2048,
        )
        assert len(synth.calls) == 1
        assert synth.calls[0]["original_query"] == "my query"
        assert synth.calls[0]["subtopics"] == ["sub1", "sub2"]
        assert synth.calls[0]["model_id"] == "claude-v2"

    @pytest.mark.asyncio
    async def test_error_simulation(self):
        """Simulated errors propagate correctly."""
        synth = InMemorySynthesizer()
        synth.error = SynthesisError("Bedrock unavailable")
        with pytest.raises(SynthesisError, match="Bedrock unavailable"):
            await synth.synthesize(
                raw_content=[], prior_context_summary=None,
                original_query="q", subtopics=["t"], model_id="m",
            )

    @pytest.mark.asyncio
    async def test_token_callback_invoked(self):
        """on_token callback receives the findings text."""
        synth = InMemorySynthesizer()
        tokens_received = []
        await synth.synthesize(
            raw_content=[],
            prior_context_summary=None,
            original_query="q",
            subtopics=["t"],
            model_id="m",
            on_token=lambda t: tokens_received.append(t),
        )
        assert len(tokens_received) == 1
        assert tokens_received[0] == synth.default_findings
