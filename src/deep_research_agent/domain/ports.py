"""Port interfaces (abstract bases) for the domain layer.

These define the provider-agnostic interfaces that adapters implement.
Following NFR-7 and BR-022: search provider, LLM backend, and report
formatter are replaceable without modifying other modules.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Callable, Optional

from .entities import (
    AppConfiguration,
    ConfigValidationResult,
    ExtractedContent,
    ReportMetadata,
    ResearchEvent,
    SearchResult,
    SynthesisResult,
)


# ============================================================
# CMP-003: Web Research Provider Interface
# ============================================================


class WebResearchProvider(ABC):
    """Abstract interface for web research operations.

    Implementations: TavilyAdapter (production), InMemoryWebResearch (test).
    """

    @abstractmethod
    async def search(self, query: str, max_results: int = 10) -> list[SearchResult]:
        """Execute a web search for the given query (API-003).

        Args:
            query: Search query string.
            max_results: Maximum number of results to return (1-20).

        Returns:
            List of SearchResult entities.

        Raises:
            WebResearchError: On API failure after retries.
        """
        ...

    @abstractmethod
    async def extract(self, urls: list[str]) -> tuple[list[ExtractedContent], list[dict]]:
        """Extract full content from specified URLs (API-004).

        Args:
            urls: List of URLs to extract (1-3 URLs).

        Returns:
            Tuple of (successful extractions, failures).
            Each failure is {url: str, error: str}.

        Raises:
            WebResearchError: On API failure after retries.
        """
        ...

    @abstractmethod
    async def crawl(self, url: str, max_pages: int = 5) -> list[ExtractedContent]:
        """Crawl additional pages from a domain (API-005).

        Args:
            url: Base URL/domain to crawl.
            max_pages: Maximum pages to crawl (1-5, hard limit).

        Returns:
            List of ExtractedContent from crawled pages.

        Raises:
            WebResearchError: On API failure after retries.
        """
        ...


# ============================================================
# CMP-004: Synthesizer Interface
# ============================================================


class Synthesizer(ABC):
    """Abstract interface for LLM synthesis operations.

    Implementations: BedrockAdapter (production), InMemorySynthesizer (test).
    """

    @abstractmethod
    async def synthesize(
        self,
        raw_content: list[dict],
        prior_context_summary: Optional[str],
        original_query: str,
        subtopics: list[str],
        model_id: str,
        max_tokens: int = 4096,
        on_token: Optional[Callable[[str], None]] = None,
    ) -> SynthesisResult:
        """Synthesize raw content into coherent findings (API-006).

        Args:
            raw_content: List of content items [{source_url, content, relevance_score}].
            prior_context_summary: Compressed findings from prior iterations (None for iteration 0).
            original_query: The user's original research query.
            subtopics: Current iteration subtopics.
            model_id: Bedrock model identifier.
            max_tokens: Maximum response tokens.
            on_token: Callback invoked for each streamed token.

        Returns:
            SynthesisResult with findings, gaps, and context summary.

        Raises:
            SynthesisError: On LLM failure after retries.
        """
        ...


# ============================================================
# CMP-005: Report Generator Interface
# ============================================================


@dataclass
class GenerateReportPayload:
    """Input for report generation (API-007)."""

    session_id: str
    original_query: str
    findings: str
    sources: list[dict] = field(default_factory=list)
    subtopics: list[str] = field(default_factory=list)
    remaining_gaps: list[str] = field(default_factory=list)
    is_partial: bool = False
    methodology_context: dict = field(default_factory=dict)


class ReportGenerator(ABC):
    """Abstract interface for report generation operations.

    Implementations: MarkdownReportGenerator (production), InMemoryReportGenerator (test).
    """

    @abstractmethod
    async def generate(self, payload: GenerateReportPayload) -> ReportMetadata:
        """Generate a structured report and write it to disk (API-007).

        Args:
            payload: All data needed to produce the report.

        Returns:
            ReportMetadata with file path information.

        Raises:
            ReportGenerationError: On file write failure or invalid content.
        """
        ...


# ============================================================
# CMP-006: Configuration Interface
# ============================================================


class ConfigurationProvider(ABC):
    """Abstract interface for configuration operations.

    Implementations: FileConfigProvider (production), InMemoryConfigProvider (test).
    """

    @abstractmethod
    def get_config(self) -> AppConfiguration:
        """Return the resolved application configuration (API-009).

        Returns:
            AppConfiguration entity.

        Raises:
            ConfigNotInitializedError: If called before validation.
        """
        ...

    @abstractmethod
    def validate_config(self) -> ConfigValidationResult:
        """Perform startup configuration validation (API-010).

        Returns:
            ConfigValidationResult with validation outcome.
        """
        ...


# ============================================================
# Event Emitter Interface
# ============================================================


class EventEmitter(ABC):
    """Interface for emitting research events (API-008)."""

    @abstractmethod
    def emit(self, event: ResearchEvent) -> None:
        """Emit a research event to subscribers."""
        ...
