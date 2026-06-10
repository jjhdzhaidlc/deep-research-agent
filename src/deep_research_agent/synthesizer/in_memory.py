"""In-memory test double for Synthesizer.

Used in unit tests to test orchestration logic without real LLM calls.
"""

from __future__ import annotations

from typing import Callable, Optional

from ..domain.entities import SynthesisResult
from ..domain.exceptions import SynthesisError
from ..domain.ports import Synthesizer


class InMemorySynthesizer(Synthesizer):
    """In-memory synthesizer for testing.

    Returns pre-configured results and records all calls.
    """

    def __init__(self) -> None:
        # Configurable responses
        self.responses: list[SynthesisResult] = []
        self._response_index: int = 0

        # Call recording
        self.calls: list[dict] = []

        # Error simulation
        self.error: Exception | None = None

        # Default response
        self.default_findings: str = "Synthesized findings from test double."
        self.default_gaps: list[str] = []
        self.default_context_summary: str = "Compressed test context."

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
        """Return pre-configured synthesis result."""
        self.calls.append(
            {
                "raw_content": raw_content,
                "prior_context_summary": prior_context_summary,
                "original_query": original_query,
                "subtopics": subtopics,
                "model_id": model_id,
                "max_tokens": max_tokens,
            }
        )

        if self.error:
            raise self.error

        # Emit tokens if callback provided
        if on_token:
            on_token(self.default_findings)

        # Return pre-configured response if available
        if self.responses and self._response_index < len(self.responses):
            result = self.responses[self._response_index]
            self._response_index += 1
            return result

        # Default response
        sources = [item.get("source_url", "") for item in raw_content if item.get("source_url")]
        return SynthesisResult(
            findings=self.default_findings,
            identified_gaps=self.default_gaps,
            context_summary=self.default_context_summary,
            sources_used=sources,
            token_count=len(self.default_findings) // 4,
        )
