"""Query decomposition and research planning.

Responsible for breaking user queries into subtopics (ResearchPlan)
and generating refinement plans from gap analysis results.
"""

from __future__ import annotations

from typing import Callable, Optional

from ..domain.entities import ResearchPlan, SynthesisResult, _new_id, _now
from ..domain.ports import Synthesizer


# System prompt for query decomposition
DECOMPOSITION_PROMPT = """You are a research planning expert. Given a user query, decompose it into concrete subtopics for web research.

Rules:
- Produce between 2 and 8 subtopics (no more than 8).
- Each subtopic must be a concrete, searchable angle — not vague or abstract.
- Subtopics must be distinct from each other (no duplicates or near-duplicates).
- Order by estimated relevance to answering the original query.

Respond in this exact JSON format:
{
    "subtopics": ["subtopic 1", "subtopic 2", ...]
}
"""


class ResearchPlanner:
    """Generates research plans from queries or gap analysis results.

    Uses the Synthesizer (LLM) for query decomposition. Enforces BR-023
    (max 8 subtopics per plan).
    """

    MAX_SUBTOPICS = 8  # BR-023

    def __init__(self, synthesizer: Synthesizer, model_id: str) -> None:
        self._synthesizer = synthesizer
        self._model_id = model_id

    async def create_initial_plan(
        self,
        query: str,
        session_id: str,
        on_token: Optional[Callable[[str], None]] = None,
    ) -> ResearchPlan:
        """Create the initial research plan from a user query.

        Decomposes the query into 2-8 subtopics via LLM call.
        BR-023: Caps at 8 subtopics.
        Falls back to heuristic decomposition if LLM call fails.
        """
        try:
            result = await self._synthesizer.synthesize(
                raw_content=[{"source_url": "user_query", "content": query, "relevance_score": 1.0}],
                prior_context_summary=None,
                original_query=query,
                subtopics=["query_decomposition"],
                model_id=self._model_id,
                max_tokens=1024,
                on_token=on_token,
            )
            subtopics = self._extract_subtopics(result, query)
        except Exception:
            # Fallback to heuristic decomposition if LLM fails
            subtopics = self._fallback_decomposition(query)

        return ResearchPlan(
            plan_id=_new_id(),
            session_id=session_id,
            iteration_number=0,
            subtopics=subtopics,
            source_gaps=None,
            created_at=_now(),
        )

    async def create_refinement_plan(
        self,
        identified_gaps: list[str],
        session_id: str,
        iteration_number: int,
        original_query: str,
        on_token: Optional[Callable[[str], None]] = None,
    ) -> ResearchPlan:
        """Create a refinement plan from gap analysis results.

        Each identified gap becomes a subtopic for the next iteration.
        BR-023: Caps at 8 subtopics.
        """
        # Gaps are already concrete search queries (per S-9)
        subtopics = identified_gaps[: self.MAX_SUBTOPICS]

        # Ensure at least 2 subtopics
        if len(subtopics) < 2:
            # If only one gap, expand it
            subtopics = subtopics + [f"{original_query} {gap}" for gap in subtopics]
            subtopics = subtopics[:2]

        return ResearchPlan(
            plan_id=_new_id(),
            session_id=session_id,
            iteration_number=iteration_number,
            subtopics=subtopics,
            source_gaps=identified_gaps,
            created_at=_now(),
        )

    def _extract_subtopics(self, result: SynthesisResult, original_query: str) -> list[str]:
        """Extract subtopics from synthesis result, enforcing bounds.

        Falls back to splitting the query if LLM output is unparseable.
        """
        # The in-memory synthesizer returns findings text; parse subtopics from it
        # In production, the LLM returns structured JSON parsed by the synthesizer
        import json

        # Try parsing from findings (which may contain JSON)
        try:
            # Look for JSON in the findings
            text = result.findings
            json_start = text.find("{")
            json_end = text.rfind("}") + 1
            if json_start >= 0 and json_end > json_start:
                data = json.loads(text[json_start:json_end])
                subtopics = data.get("subtopics", [])
                if isinstance(subtopics, list) and len(subtopics) >= 2:
                    return subtopics[: self.MAX_SUBTOPICS]
        except (json.JSONDecodeError, ValueError):
            pass

        # Try using identified_gaps as subtopics (alternative LLM output format)
        if result.identified_gaps and len(result.identified_gaps) >= 2:
            return result.identified_gaps[: self.MAX_SUBTOPICS]

        # Fallback: generate basic subtopics from the query
        return self._fallback_decomposition(original_query)

    def _fallback_decomposition(self, query: str) -> list[str]:
        """Simple fallback when LLM decomposition fails.

        Generates basic subtopics from the query itself.
        """
        words = query.split()
        if len(words) >= 4:
            # Split into two halves as subtopics
            mid = len(words) // 2
            return [
                " ".join(words[:mid]),
                " ".join(words[mid:]),
                f"{query} overview",
            ]
        return [
            f"{query} overview",
            f"{query} details",
            f"{query} examples",
        ]
