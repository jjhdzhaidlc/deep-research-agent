"""Unit tests for Web Research Provider (CMP-003) using in-memory test double."""

import pytest

from deep_research_agent.domain.entities import (
    ExtractedContent,
    ExtractionMethod,
    SearchResult,
)
from deep_research_agent.domain.exceptions import WebResearchError
from deep_research_agent.web_research.in_memory import InMemoryWebResearch


class TestInMemorySearch:
    """Tests for search operation via in-memory double."""

    @pytest.mark.asyncio
    async def test_default_search_returns_result(self):
        """Default behavior returns a generic result."""
        provider = InMemoryWebResearch()
        results = await provider.search("Python best practices")
        assert len(results) == 1
        assert results[0].search_query == "Python best practices"
        assert results[0].relevance_score == 0.8

    @pytest.mark.asyncio
    async def test_pre_configured_search_responses(self):
        """Returns pre-configured results for specific queries."""
        provider = InMemoryWebResearch()
        provider.search_responses["AI safety"] = [
            SearchResult(
                url="https://ai-safety.org",
                title="AI Safety Guide",
                snippet="Comprehensive guide...",
                relevance_score=0.95,
                search_query="AI safety",
            ),
            SearchResult(
                url="https://example.com/ai",
                title="AI Overview",
                snippet="Overview of AI...",
                relevance_score=0.7,
                search_query="AI safety",
            ),
        ]
        results = await provider.search("AI safety")
        assert len(results) == 2
        assert results[0].relevance_score == 0.95

    @pytest.mark.asyncio
    async def test_max_results_honored(self):
        """max_results limits the number of results returned."""
        provider = InMemoryWebResearch()
        provider.search_responses["test"] = [
            SearchResult(url=f"https://example.com/{i}", title=f"Result {i}",
                        snippet="...", relevance_score=0.9 - i * 0.1, search_query="test")
            for i in range(10)
        ]
        results = await provider.search("test", max_results=3)
        assert len(results) == 3

    @pytest.mark.asyncio
    async def test_search_calls_recorded(self):
        """All search calls are recorded for assertion."""
        provider = InMemoryWebResearch()
        await provider.search("query1")
        await provider.search("query2", max_results=5)
        assert len(provider.search_calls) == 2
        assert provider.search_calls[0] == {"query": "query1", "max_results": 10}
        assert provider.search_calls[1] == {"query": "query2", "max_results": 5}

    @pytest.mark.asyncio
    async def test_search_error_simulation(self):
        """Simulated errors propagate correctly."""
        provider = InMemoryWebResearch()
        provider.search_error = WebResearchError("API rate limited")
        with pytest.raises(WebResearchError, match="API rate limited"):
            await provider.search("anything")


class TestInMemoryExtract:
    """Tests for extract operation via in-memory double."""

    @pytest.mark.asyncio
    async def test_default_extract_returns_content(self):
        """Default behavior generates content for each URL."""
        provider = InMemoryWebResearch()
        successes, failures = await provider.extract(["https://example.com"])
        assert len(successes) == 1
        assert len(failures) == 0
        assert successes[0].source_url == "https://example.com"
        assert successes[0].extraction_method == ExtractionMethod.EXTRACT

    @pytest.mark.asyncio
    async def test_multiple_urls_extracted(self):
        """Handles multiple URLs."""
        provider = InMemoryWebResearch()
        urls = ["https://a.com", "https://b.com", "https://c.com"]
        successes, failures = await provider.extract(urls)
        assert len(successes) == 3

    @pytest.mark.asyncio
    async def test_extract_calls_recorded(self):
        """Extract calls are recorded."""
        provider = InMemoryWebResearch()
        await provider.extract(["https://example.com"])
        assert len(provider.extract_calls) == 1
        assert provider.extract_calls[0]["urls"] == ["https://example.com"]


class TestInMemoryCrawl:
    """Tests for crawl operation via in-memory double."""

    @pytest.mark.asyncio
    async def test_default_crawl_returns_page(self):
        """Default behavior returns one crawled page."""
        provider = InMemoryWebResearch()
        results = await provider.crawl("https://example.com")
        assert len(results) == 1
        assert results[0].extraction_method == ExtractionMethod.CRAWL

    @pytest.mark.asyncio
    async def test_crawl_max_pages_honored(self):
        """max_pages limits the number of results."""
        provider = InMemoryWebResearch()
        provider.crawl_responses["https://example.com"] = [
            ExtractedContent(
                source_url=f"https://example.com/page-{i}",
                content=f"Page {i} content",
                content_length=14,
                extraction_method=ExtractionMethod.CRAWL,
            )
            for i in range(10)
        ]
        results = await provider.crawl("https://example.com", max_pages=3)
        assert len(results) == 3

    @pytest.mark.asyncio
    async def test_crawl_calls_recorded(self):
        """Crawl calls are recorded."""
        provider = InMemoryWebResearch()
        await provider.crawl("https://example.com", max_pages=5)
        assert len(provider.crawl_calls) == 1
        assert provider.crawl_calls[0] == {"url": "https://example.com", "max_pages": 5}
