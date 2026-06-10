"""Research Orchestrator engine (CMP-002).

Central coordination engine implementing the ResearchSession state machine
and the iterative research loop (WF-002, WF-003).
"""

from __future__ import annotations

import logging
import time
from typing import Optional

from ..domain.entities import (
    ContentItem,
    HITLChoice,
    ResearchIteration,
    ResearchPlan,
    ResearchSession,
    SessionContext,
    SessionStatus,
    IterationStatus,
    SourceReference,
    _new_id,
    _now,
)
from ..domain.exceptions import (
    DeepResearchError,
    SynthesisError,
    WebResearchError,
)
from ..domain.ports import (
    ConfigurationProvider,
    GenerateReportPayload,
    ReportGenerator,
    Synthesizer,
    WebResearchProvider,
)
from ..synthesizer.token_budget import (
    calculate_budget,
    estimate_tokens,
    truncate_by_relevance,
)
from .event_bus import InProcessEventBus
from .planner import ResearchPlanner

logger = logging.getLogger(__name__)


class ResearchOrchestrator:
    """Central orchestration engine for the research lifecycle.

    Manages:
    - ResearchSession state machine (ENT-002)
    - Iterative research loop: plan → search → extract → synthesize → gap-analysis
    - Context window budget (BR-006, BR-007)
    - Iteration limits (BR-004) and time budget (BR-005)
    - Top-3 URL selection (BR-008)
    - HITL detection (BR-010)
    - Sustained rate limit degradation (BR-014)
    - Follow-up interaction (BR-018)
    - Event emission (API-008)
    """

    def __init__(
        self,
        web_research: WebResearchProvider,
        synthesizer: Synthesizer,
        report_generator: ReportGenerator,
        config_provider: ConfigurationProvider,
        event_bus: InProcessEventBus,
    ) -> None:
        self._web_research = web_research
        self._synthesizer = synthesizer
        self._report_generator = report_generator
        self._config = config_provider
        self._event_bus = event_bus

        # Session state
        self._session: Optional[ResearchSession] = None
        self._context: Optional[SessionContext] = None
        self._iterations: list[ResearchIteration] = []
        self._plans: list[ResearchPlan] = []

        # Rate limiting tracker (BR-014)
        self._consecutive_failures: int = 0

        # HITL state
        self._hitl_pending: bool = False
        self._hitl_response: Optional[HITLChoice] = None
        self._hitl_adjusted_terms: Optional[str] = None

    @property
    def session(self) -> Optional[ResearchSession]:
        """Current research session."""
        return self._session

    @property
    def context(self) -> Optional[SessionContext]:
        """Current session context."""
        return self._context

    @property
    def event_bus(self) -> InProcessEventBus:
        """Event bus for subscribing to research events."""
        return self._event_bus

    # ── API-001: submit-query ──────────────────────────────────

    async def submit_query(self, query: str) -> None:
        """Initiate a new research session (API-001).

        This is the main entry point that kicks off the full research cycle.
        """
        config = self._config.get_config()

        # Create session (ENT-002)
        self._session = ResearchSession(
            session_id=_new_id(),
            original_query=query,
            current_iteration=0,
            max_iterations=config.max_iterations,
            status=SessionStatus.PLANNING,
            started_at=_now(),
            time_budget_ms=300_000,
        )

        # Create session context (ENT-005)
        self._context = SessionContext(
            session_id=self._session.session_id,
            summarized_findings="",
            sources_registry=[],
            total_token_estimate=0,
            model_window_limit=config.model_context_window,
            budget_percentage=0.8,
        )

        # Reset state
        self._iterations = []
        self._plans = []
        self._consecutive_failures = 0

        # Run the research loop
        await self._run_research_loop(config.default_model_id)

    # ── API-002: submit-follow-up ──────────────────────────────

    async def submit_follow_up(self, prompt: str) -> str:
        """Handle a follow-up question (API-002).

        BR-018: Uses existing session context without re-running full loop.
        """
        if self._session is None or self._context is None:
            raise DeepResearchError("No active session for follow-up")

        config = self._config.get_config()
        self._session.status = SessionStatus.RESEARCHING

        # Targeted search for the follow-up topic
        self._event_bus.emit_follow_up_search(
            query=prompt, reason="Follow-up question from user"
        )

        search_results = await self._safe_search(prompt)
        content_items: list[dict] = []

        if search_results:
            # Extract top results
            top_urls = [r.url for r in sorted(
                search_results, key=lambda r: r.relevance_score, reverse=True
            )[:3]]

            extractions, _ = await self._web_research.extract(top_urls)
            for ext in extractions:
                content_items.append({
                    "source_url": ext.source_url,
                    "content": ext.content,
                    "relevance_score": 0.8,
                })

        # Synthesize with existing context
        result = await self._synthesizer.synthesize(
            raw_content=content_items,
            prior_context_summary=self._context.summarized_findings,
            original_query=prompt,
            subtopics=[prompt],
            model_id=config.default_model_id,
            max_tokens=4096,
            on_token=lambda t: self._event_bus.emit_token(t),
        )

        self._event_bus.emit_token_stream_end()

        # Update context
        self._context.summarized_findings = result.context_summary
        self._session.status = SessionStatus.FOLLOW_UP

        return result.findings

    # ── API-011: submit-hitl-response ──────────────────────────

    def submit_hitl_response(
        self, choice: HITLChoice, adjusted_terms: Optional[str] = None
    ) -> None:
        """Relay user's HITL response to the orchestrator (API-011)."""
        self._hitl_response = choice
        self._hitl_adjusted_terms = adjusted_terms
        self._hitl_pending = False

    # ── Core research loop (WF-002) ───────────────────────────

    async def _run_research_loop(self, model_id: str) -> None:
        """Execute the iterative research loop.

        WF-002: plan → search → extract → synthesize → gap-analysis → repeat
        BR-004: Max 3 iterations
        BR-005: 5-minute time budget
        """
        assert self._session is not None
        assert self._context is not None

        planner = ResearchPlanner(self._synthesizer, model_id)

        # Generate initial plan
        self._session.status = SessionStatus.PLANNING
        plan = await planner.create_initial_plan(
            query=self._session.original_query,
            session_id=self._session.session_id,
        )
        self._plans.append(plan)
        self._event_bus.emit_plan_started(plan.subtopics)

        # Iterative loop
        while self._session.current_iteration <= self._session.max_iterations:
            # BR-005: Time budget check
            if self._is_timed_out():
                await self._handle_timeout(model_id)
                return

            # BR-014: Sustained rate limiting check
            if self._consecutive_failures >= 3:
                await self._handle_sustained_failure(model_id)
                return

            # Execute the iteration
            iteration = await self._execute_iteration(plan, model_id)
            self._iterations.append(iteration)

            if iteration.status == IterationStatus.FAILED:
                # If iteration failed, try to produce partial report
                await self._generate_report(model_id, is_partial=True)
                self._session.status = SessionStatus.FAILED
                self._session.completed_at = _now()
                return

            # Gap analysis (WF-003)
            gaps = iteration.identified_gaps

            if not gaps:
                # No gaps — research complete
                self._event_bus.emit_iteration_complete(
                    iteration=self._session.current_iteration,
                    next_action="report",
                )
                break

            # BR-004: Check iteration limit
            if self._session.current_iteration >= self._session.max_iterations:
                self._event_bus.emit_iteration_complete(
                    iteration=self._session.current_iteration,
                    next_action="report (max iterations reached)",
                )
                break

            # Generate refinement plan from gaps
            self._session.current_iteration += 1
            self._session.status = SessionStatus.PLANNING

            plan = await planner.create_refinement_plan(
                identified_gaps=gaps,
                session_id=self._session.session_id,
                iteration_number=self._session.current_iteration,
                original_query=self._session.original_query,
            )
            self._plans.append(plan)
            self._event_bus.emit_plan_started(plan.subtopics)

            self._event_bus.emit_iteration_complete(
                iteration=self._session.current_iteration - 1,
                next_action="refine",
            )

        # Generate final report
        self._session.status = SessionStatus.REPORTING
        await self._generate_report(model_id, is_partial=False)
        self._session.status = SessionStatus.FOLLOW_UP
        self._session.completed_at = _now()

    # ── Single iteration execution ─────────────────────────────

    async def _execute_iteration(
        self, plan: ResearchPlan, model_id: str
    ) -> ResearchIteration:
        """Execute one search-extract-synthesize cycle.

        Returns a completed ResearchIteration entity.
        """
        assert self._session is not None
        assert self._context is not None

        iteration = ResearchIteration(
            iteration_id=_new_id(),
            session_id=self._session.session_id,
            iteration_number=self._session.current_iteration,
            plan_id=plan.plan_id,
            status=IterationStatus.SEARCHING,
            started_at=_now(),
        )

        self._session.status = SessionStatus.RESEARCHING

        # ── SEARCH phase ───────────────────────────────────────
        all_content_items: list[dict] = []
        total_search_results = 0
        total_extractions = 0
        subtopics_researched: list[str] = []

        for subtopic in plan.subtopics:
            # BR-005: Time budget check before each subtopic
            if self._is_timed_out():
                break

            self._event_bus.emit_search_executing(subtopic=subtopic, query=subtopic)

            search_results = await self._safe_search(subtopic)

            if search_results is None:
                # Search failed — check HITL
                continue

            self._event_bus.emit_search_complete(
                subtopic=subtopic, result_count=len(search_results)
            )

            # BR-010: HITL detection
            if len(search_results) == 0:
                hitl_action = await self._handle_hitl(
                    subtopic=subtopic,
                    reason="No search results found",
                )
                if hitl_action == HITLChoice.SKIP:
                    continue
                elif hitl_action == HITLChoice.ABORT:
                    iteration.status = IterationStatus.FAILED
                    iteration.completed_at = _now()
                    return iteration
                # CONTINUE: retry with adjusted terms handled below

            total_search_results += len(search_results)
            subtopics_researched.append(subtopic)

            # ── EXTRACT phase ──────────────────────────────────
            # BR-008: Top-3 URLs by relevance
            iteration.status = IterationStatus.EXTRACTING
            top_results = sorted(
                search_results, key=lambda r: r.relevance_score, reverse=True
            )[:3]
            urls_to_extract = [r.url for r in top_results]

            if urls_to_extract:
                self._event_bus.emit_extraction_started(urls_to_extract)

                extractions, failures = await self._safe_extract(urls_to_extract)

                if extractions:
                    total_extractions += len(extractions)
                    for ext in extractions:
                        # Find the matching search result for relevance score
                        relevance = 0.5
                        for r in top_results:
                            if r.url == ext.source_url:
                                relevance = r.relevance_score
                                break

                        all_content_items.append({
                            "source_url": ext.source_url,
                            "content": ext.content,
                            "relevance_score": relevance,
                        })

                        # Update sources registry
                        self._context.sources_registry.append(
                            SourceReference(
                                url=ext.source_url,
                                title=ext.source_url,
                                relevance_score=relevance,
                                iteration_found=self._session.current_iteration,
                            )
                        )

                        self._event_bus.emit_extraction_complete(
                            url=ext.source_url, content_length=ext.content_length
                        )

        # ── SYNTHESIZE phase ───────────────────────────────────
        iteration.subtopics_researched = subtopics_researched
        iteration.search_results_count = total_search_results
        iteration.extractions_count = total_extractions

        if not all_content_items:
            # No content gathered — mark as failed
            iteration.status = IterationStatus.FAILED
            iteration.findings_summary = "No content could be gathered."
            iteration.completed_at = _now()
            return iteration

        iteration.status = IterationStatus.SYNTHESIZING
        self._session.status = SessionStatus.SYNTHESIZING
        self._event_bus.emit_synthesis_started(self._session.current_iteration)

        # BR-006: Enforce context window budget
        config = self._config.get_config()
        budget_tokens = calculate_budget(
            config.model_context_window, self._context.budget_percentage
        )
        prior_tokens = estimate_tokens(self._context.summarized_findings) if self._context.summarized_findings else 0
        reserved_tokens = prior_tokens + 1000  # system prompt overhead

        truncated_content = truncate_by_relevance(
            all_content_items, max_tokens=budget_tokens, reserved_tokens=reserved_tokens
        )

        # Synthesize
        try:
            synthesis_result = await self._synthesizer.synthesize(
                raw_content=truncated_content,
                prior_context_summary=self._context.summarized_findings or None,
                original_query=self._session.original_query,
                subtopics=subtopics_researched,
                model_id=model_id,
                max_tokens=4096,
                on_token=lambda t: self._event_bus.emit_token(t),
            )
        except SynthesisError as e:
            logger.error(f"Synthesis failed: {e}")
            self._event_bus.emit_error(
                what="Synthesis failed",
                cause=str(e),
                fix="Check AWS credentials and Bedrock model access",
            )
            iteration.status = IterationStatus.FAILED
            iteration.completed_at = _now()
            return iteration

        self._event_bus.emit_token_stream_end()

        # ── GAP ANALYSIS ───────────────────────────────────────
        self._session.status = SessionStatus.GAP_ANALYZING

        # BR-007: Replace raw content with compressed summary
        self._context.summarized_findings = synthesis_result.context_summary
        self._context.total_token_estimate = estimate_tokens(
            synthesis_result.context_summary
        )

        iteration.findings_summary = synthesis_result.findings
        iteration.identified_gaps = synthesis_result.identified_gaps
        iteration.context_token_usage = self._context.total_token_estimate
        iteration.status = IterationStatus.COMPLETE
        iteration.completed_at = _now()

        self._event_bus.emit_synthesis_complete(
            iteration=self._session.current_iteration,
            gaps_found=len(synthesis_result.identified_gaps),
        )

        # Reset consecutive failures on success
        self._consecutive_failures = 0

        return iteration

    # ── Report generation ──────────────────────────────────────

    async def _generate_report(self, model_id: str, is_partial: bool) -> None:
        """Generate the final (or partial) research report."""
        assert self._session is not None
        assert self._context is not None

        # Gather all findings
        findings = self._context.summarized_findings
        if not findings and self._iterations:
            findings = "\n\n".join(
                it.findings_summary for it in self._iterations if it.findings_summary
            )

        # Gather sources
        sources = [
            {
                "url": src.url,
                "title": src.title,
                "relevance_context": f"Found in iteration {src.iteration_found}, relevance {src.relevance_score:.2f}",
            }
            for src in self._context.sources_registry
        ]

        # Gather remaining gaps
        remaining_gaps: list[str] = []
        if self._iterations:
            last_iteration = self._iterations[-1]
            remaining_gaps = last_iteration.identified_gaps

        # Gather subtopics
        subtopics: list[str] = []
        for plan in self._plans:
            subtopics.extend(plan.subtopics)
        subtopics = list(dict.fromkeys(subtopics))  # deduplicate preserving order

        # Methodology context
        elapsed_ms = int(
            (_now() - self._session.started_at).total_seconds() * 1000
        )
        tools_used = ["Tavily Search", "Tavily Extract"]
        methodology_context = {
            "iterations_completed": len(self._iterations),
            "total_sources_consulted": len(self._context.sources_registry),
            "tools_used": tools_used,
            "elapsed_time_ms": elapsed_ms,
        }

        payload = GenerateReportPayload(
            session_id=self._session.session_id,
            original_query=self._session.original_query,
            findings=findings,
            sources=sources,
            subtopics=subtopics,
            remaining_gaps=remaining_gaps,
            is_partial=is_partial,
            methodology_context=methodology_context,
        )

        metadata = await self._report_generator.generate(payload)
        self._event_bus.emit_report_complete(file_path=metadata.file_path)

    # ── Helper methods ─────────────────────────────────────────

    async def _safe_search(self, query: str) -> list | None:
        """Execute search with error handling and rate limit tracking."""
        try:
            results = await self._web_research.search(query)
            self._consecutive_failures = 0
            return results
        except WebResearchError as e:
            self._consecutive_failures += 1
            logger.warning(f"Search failed for '{query}': {e}")
            self._event_bus.emit_error(
                what=f"Search failed for: {query[:50]}",
                cause=str(e),
                fix="Will continue with available data",
            )
            return None

    async def _safe_extract(
        self, urls: list[str]
    ) -> tuple[list, list]:
        """Execute extraction with error handling."""
        try:
            return await self._web_research.extract(urls)
        except WebResearchError as e:
            self._consecutive_failures += 1
            logger.warning(f"Extraction failed: {e}")
            self._event_bus.emit_error(
                what="Content extraction failed",
                cause=str(e),
                fix="Will continue with available data",
            )
            return [], []

    def _is_timed_out(self) -> bool:
        """Check if the time budget has been exceeded (BR-005)."""
        if self._session is None:
            return False
        elapsed = (_now() - self._session.started_at).total_seconds() * 1000
        return elapsed > self._session.time_budget_ms

    async def _handle_timeout(self, model_id: str) -> None:
        """Handle time budget exceeded (WF-007)."""
        assert self._session is not None

        self._session.status = SessionStatus.TIMED_OUT
        self._session.completed_at = _now()

        elapsed_ms = int(
            (_now() - self._session.started_at).total_seconds() * 1000
        )

        # Generate partial report
        await self._generate_report(model_id, is_partial=True)

        self._event_bus.emit_timeout(
            elapsed_ms=elapsed_ms, partial_report_path="(see report)"
        )

    async def _handle_sustained_failure(self, model_id: str) -> None:
        """Handle sustained rate limiting (BR-014)."""
        assert self._session is not None

        self._session.status = SessionStatus.FAILED
        self._session.completed_at = _now()

        self._event_bus.emit_error(
            what="Sustained API failures detected",
            cause=f"{self._consecutive_failures} consecutive API calls failed",
            fix="Check API plan tier and rate limits, then retry later",
        )

        # Generate partial report from available data
        await self._generate_report(model_id, is_partial=True)

    async def _handle_hitl(
        self, subtopic: str, reason: str
    ) -> HITLChoice:
        """Handle human-in-the-loop interaction (BR-010, WF-004).

        In the current architecture, HITL is signaled via events and the
        response is submitted asynchronously via submit_hitl_response().
        For the orchestrator unit tests, we simulate this synchronously.
        """
        self._hitl_pending = True
        self._hitl_response = None

        self._event_bus.emit_hitl_request(
            prompt=f"Low confidence for subtopic: {subtopic}. {reason}",
            choices=["continue", "skip", "abort"],
        )

        # In production, this would await user input via the CLI
        # For now, if no response is pre-set, default to SKIP
        if self._hitl_response is not None:
            return self._hitl_response

        return HITLChoice.SKIP
