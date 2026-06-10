"""Tavily API adapter for web research operations (CMP-003).

Implements the WebResearchProvider interface using Tavily Search, Extract,
and Crawl APIs.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any

from ..domain.entities import (
    ExtractedContent,
    ExtractionMethod,
    SearchResult,
)
from ..domain.exceptions import StructuredError, WebResearchError
from ..domain.ports import WebResearchProvider
from ..domain.resilience import retry_with_backoff

logger = logging.getLogger(__name__)


class TavilyAdapter(WebResearchProvider):
    """Production Tavily API adapter.

    Uses the Tavily Python SDK for search, extract, and crawl operations.
    Implements retry logic per BR-012 (2 retries, exponential backoff).
    """

    def __init__(self, api_key: str | None = None) -> None:
        """Initialize with API key from env or parameter."""
        self._api_key = api_key or os.environ.get("TAVILY_API_KEY", "")
        self._client: Any = None

    def _get_client(self) -> Any:
        """Lazy-init the Tavily client."""
        if self._client is None:
            try:
                from tavily import TavilyClient  # type: ignore[import-untyped]

                self._client = TavilyClient(api_key=self._api_key)
            except ImportError:
                raise WebResearchError(
                    "Tavily SDK not installed",
                    structured=StructuredError(
                        what="Tavily Python SDK is not installed",
                        cause="The 'tavily-python' package is not in the environment",
                        fix="Run: uv add tavily-python",
                    ),
                )
        return self._client

    async def search(self, query: str, max_results: int = 10) -> list[SearchResult]:
        """Execute a web search via Tavily Search API (API-003).

        BR-012: Retries up to 2 times with exponential backoff.
        """

        async def _do_search() -> list[SearchResult]:
            client = self._get_client()
            response = client.search(query=query, max_results=max_results)
            results = []
            for item in response.get("results", []):
                results.append(
                    SearchResult(
                        url=item.get("url", ""),
                        title=item.get("title", ""),
                        snippet=item.get("content", ""),
                        relevance_score=item.get("score", 0.0),
                        search_query=query,
                    )
                )
            return results

        try:
            return await retry_with_backoff(
                operation=_do_search,
                max_retries=2,
                base_delay_seconds=1.0,
                operation_name=f"Tavily search: {query[:50]}",
            )
        except Exception as e:
            raise WebResearchError(
                f"Search failed for query: {query}",
                structured=StructuredError(
                    what=f"Web search failed for: {query[:80]}",
                    cause=str(e),
                    fix="Check your TAVILY_API_KEY and network connection, or try again later",
                ),
            ) from e

    async def extract(self, urls: list[str]) -> tuple[list[ExtractedContent], list[dict]]:
        """Extract content from URLs via Tavily Extract API (API-004).

        BR-012: Retries up to 2 times with exponential backoff.
        """

        async def _do_extract() -> tuple[list[ExtractedContent], list[dict]]:
            client = self._get_client()
            response = client.extract(urls=urls)
            successes: list[ExtractedContent] = []
            failures: list[dict] = []

            for item in response.get("results", []):
                content = item.get("raw_content", "") or item.get("content", "")
                successes.append(
                    ExtractedContent(
                        source_url=item.get("url", ""),
                        content=content,
                        content_length=len(content),
                        extraction_method=ExtractionMethod.EXTRACT,
                        extracted_at=datetime.now(timezone.utc),
                    )
                )

            for item in response.get("failed_results", []):
                failures.append(
                    {"url": item.get("url", ""), "error": item.get("error", "Unknown")}
                )

            return successes, failures

        try:
            return await retry_with_backoff(
                operation=_do_extract,
                max_retries=2,
                base_delay_seconds=1.0,
                operation_name=f"Tavily extract: {len(urls)} URLs",
            )
        except Exception as e:
            raise WebResearchError(
                f"Extraction failed for {len(urls)} URLs",
                structured=StructuredError(
                    what=f"Content extraction failed for {len(urls)} URLs",
                    cause=str(e),
                    fix="Check your TAVILY_API_KEY and that the URLs are accessible",
                ),
            ) from e

    async def crawl(self, url: str, max_pages: int = 5) -> list[ExtractedContent]:
        """Crawl pages from a domain via Tavily Crawl API (API-005).

        BR-009: Hard limit of 5 pages per domain.
        BR-012: Retries up to 2 times with exponential backoff.
        """
        # BR-009: Enforce hard limit
        max_pages = min(max_pages, 5)

        async def _do_crawl() -> list[ExtractedContent]:
            client = self._get_client()
            response = client.crawl(url=url, max_pages=max_pages)
            results: list[ExtractedContent] = []

            for item in response.get("results", []):
                content = item.get("raw_content", "") or item.get("content", "")
                results.append(
                    ExtractedContent(
                        source_url=item.get("url", ""),
                        content=content,
                        content_length=len(content),
                        extraction_method=ExtractionMethod.CRAWL,
                        extracted_at=datetime.now(timezone.utc),
                    )
                )

            return results

        try:
            return await retry_with_backoff(
                operation=_do_crawl,
                max_retries=2,
                base_delay_seconds=1.0,
                operation_name=f"Tavily crawl: {url}",
            )
        except Exception as e:
            raise WebResearchError(
                f"Crawl failed for: {url}",
                structured=StructuredError(
                    what=f"Website crawl failed for: {url}",
                    cause=str(e),
                    fix="Check your TAVILY_API_KEY and that the URL is accessible",
                ),
            ) from e
