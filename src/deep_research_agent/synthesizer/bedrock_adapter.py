"""Bedrock LLM adapter for synthesis operations (CMP-004).

Implements the Synthesizer interface using Amazon Bedrock via Strands SDK.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Callable, Optional

from ..domain.entities import SynthesisResult
from ..domain.exceptions import StructuredError, SynthesisError
from ..domain.ports import Synthesizer
from ..domain.resilience import retry_with_backoff

logger = logging.getLogger(__name__)

SYNTHESIS_SYSTEM_PROMPT = """You are a research synthesis expert. Given raw content from web sources, you must:

1. **Synthesize** the content into coherent, structured findings organized by the provided subtopics.
2. **Identify gaps** — express them as concrete search queries (not abstract observations). Each gap should be an executable search query that could fill missing information.
3. **Produce a compressed context summary** — a concise summary of all findings suitable for passing as context to the next iteration. This must be substantially shorter than the raw content.

Respond in this exact JSON format:
{
    "findings": "<structured synthesis organized by subtopic>",
    "identified_gaps": ["<concrete search query 1>", "<concrete search query 2>"],
    "context_summary": "<compressed summary for next iteration>",
    "sources_used": ["<url1>", "<url2>"]
}

If no gaps remain, return an empty list for identified_gaps.
"""


class BedrockSynthesizer(Synthesizer):
    """Production Bedrock adapter using Strands Agents SDK.

    BR-013: Retries up to 2 times with exponential backoff.
    BR-006: Respects 80% context window budget (enforced by caller).
    """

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
        """Synthesize content via Bedrock LLM call (API-006).

        Uses Strands SDK for the LLM call with streaming support.
        BR-013: Retries up to 2 times on failure.
        """

        async def _do_synthesize() -> SynthesisResult:
            return await self._invoke_llm(
                raw_content=raw_content,
                prior_context_summary=prior_context_summary,
                original_query=original_query,
                subtopics=subtopics,
                model_id=model_id,
                max_tokens=max_tokens,
                on_token=on_token,
            )

        try:
            return await retry_with_backoff(
                operation=_do_synthesize,
                max_retries=2,
                base_delay_seconds=1.0,
                operation_name="Bedrock synthesis",
            )
        except SynthesisError:
            raise
        except Exception as e:
            raise SynthesisError(
                f"Synthesis failed: {e}",
                structured=StructuredError(
                    what="LLM synthesis failed after retries",
                    cause=str(e),
                    fix="Check AWS credentials, verify Bedrock model access, or try again later",
                ),
            ) from e

    async def _invoke_llm(
        self,
        raw_content: list[dict],
        prior_context_summary: Optional[str],
        original_query: str,
        subtopics: list[str],
        model_id: str,
        max_tokens: int,
        on_token: Optional[Callable[[str], None]],
    ) -> SynthesisResult:
        """Invoke the LLM via Strands SDK."""
        try:
            from strands import Agent  # type: ignore[import-untyped]
        except ImportError:
            raise SynthesisError(
                "Strands SDK not available",
                structured=StructuredError(
                    what="Strands Agents SDK is not installed",
                    cause="The 'strands-agents' package is not in the environment",
                    fix="Run: uv add strands-agents",
                ),
            )

        # Build the user message
        user_message = self._build_user_message(
            raw_content=raw_content,
            prior_context_summary=prior_context_summary,
            original_query=original_query,
            subtopics=subtopics,
        )

        # Create an agent for synthesis (no tools needed, just LLM inference)
        agent = Agent(
            model=model_id,
            system_prompt=SYNTHESIS_SYSTEM_PROMPT,
        )

        # Invoke the agent
        response = agent(user_message)
        response_text = str(response)

        # Parse the structured response
        return self._parse_response(response_text, on_token)

    def _build_user_message(
        self,
        raw_content: list[dict],
        prior_context_summary: Optional[str],
        original_query: str,
        subtopics: list[str],
    ) -> str:
        """Build the user message for the synthesis LLM call."""
        parts = [
            f"## Original Research Query\n{original_query}\n",
            f"## Subtopics to Synthesize\n" + "\n".join(f"- {s}" for s in subtopics) + "\n",
        ]

        if prior_context_summary:
            parts.append(f"## Prior Research Context\n{prior_context_summary}\n")

        parts.append("## Raw Content from Sources\n")
        for item in raw_content:
            parts.append(
                f"### Source: {item.get('source_url', 'unknown')}\n"
                f"Relevance: {item.get('relevance_score', 0.0):.2f}\n"
                f"Content:\n{item.get('content', '')}\n"
            )

        return "\n".join(parts)

    def _parse_response(
        self, response_text: str, on_token: Optional[Callable[[str], None]]
    ) -> SynthesisResult:
        """Parse the LLM response into a SynthesisResult."""
        # Emit tokens if callback provided (for streaming visibility)
        if on_token:
            on_token(response_text)

        # Try to parse as JSON
        try:
            # Find JSON in the response (may be wrapped in markdown code block)
            json_start = response_text.find("{")
            json_end = response_text.rfind("}") + 1
            if json_start >= 0 and json_end > json_start:
                json_str = response_text[json_start:json_end]
                data = json.loads(json_str)
                return SynthesisResult(
                    findings=data.get("findings", response_text),
                    identified_gaps=data.get("identified_gaps", []),
                    context_summary=data.get("context_summary", ""),
                    sources_used=data.get("sources_used", []),
                    token_count=len(response_text) // 4,  # Rough estimate
                )
        except (json.JSONDecodeError, ValueError):
            pass

        # Fallback: treat entire response as findings
        return SynthesisResult(
            findings=response_text,
            identified_gaps=[],
            context_summary=response_text[:500],
            sources_used=[],
            token_count=len(response_text) // 4,
        )
