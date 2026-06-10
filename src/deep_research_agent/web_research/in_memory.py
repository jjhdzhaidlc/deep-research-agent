"""In-memory test double for WebResearchProvider.

Used in unit tests to test orchestration logic without real API calls.
"""

from __future__ import annotations

from datetime import datetime, timezone

from ..domain.entities import (
    ExtractedContent,
    ExtractionMethod,
    SearchResult,
)
from ..domain.ports import WebResearchProvider


class InMemoryWebResearch(WebResearchProvider):
    """In-memory web research provider for testing.

    Pre-configured responses can be set, and all calls are recorded.
    """

    def __init__(self) -> None:
        # Configurable responses
        self.search_responses: dict[str, list[SearchResult]] = {}
        self.extract_responses: dict[str, ExtractedContent] = {}
        self.crawl_responses: dict[str, list[ExtractedContent]] = {}

        # Call recording
        self.search_calls: list[dict] = []
        self.extract_calls: list[dict] = []
        self.crawl_calls: list[dict] = []

        # Error simulation
        self.search_error: Exception | None = None
        self.extract_error: Exception | None = None
        self.crawl_error: Exception | None = None

    async def search(self, query: str, max_results: int = 10) -> list[SearchResult]:
        """Return pre-configured search results."""
        self.search_calls.append({"query": query, "max_results": max_results})

        if self.search_error:
            raise self.search_error

        if query in self.search_responses:
            return self.search_responses[query][:max_results]

        # Default: return a generic result
        return [
            SearchResult(
                url=f"https://example.com/{query.replace(' ', '-')}",
                title=f"Result for: {query}",
                snippet=f"Snippet about {query}...",
                relevance_score=0.8,
                search_query=query,
            )
        ]

    async def extract(self, urls: list[str]) -> tuple[list[ExtractedContent], list[dict]]:
        """Return pre-configured extracted content."""
        self.extract_calls.append({"urls": urls})

        if self.extract_error:
            raise self.extract_error

        successes: list[ExtractedContent] = []
        failures: list[dict] = []

        for url in urls:
            if url in self.extract_responses:
                successes.append(self.extract_responses[url])
            else:
                # Default: generate content
                content = f"Full content from {url}"
                successes.append(
                    ExtractedContent(
                        source_url=url,
                        content=content,
                        content_length=len(content),
                        extraction_method=ExtractionMethod.EXTRACT,
                        extracted_at=datetime.now(timezone.utc),
                    )
                )

        return successes, failures

    async def crawl(self, url: str, max_pages: int = 5) -> list[ExtractedContent]:
        """Return pre-configured crawl results."""
        self.crawl_calls.append({"url": url, "max_pages": max_pages})

        if self.crawl_error:
            raise self.crawl_error

        if url in self.crawl_responses:
            return self.crawl_responses[url][:max_pages]

        # Default: return one crawled page
        content = f"Crawled content from {url}"
        return [
            ExtractedContent(
                source_url=f"{url}/page-1",
                content=content,
                content_length=len(content),
                extraction_method=ExtractionMethod.CRAWL,
                extracted_at=datetime.now(timezone.utc),
            )
        ]
