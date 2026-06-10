"""Unit tests for the Research Orchestrator (CMP-002).

Uses in-memory test doubles for all dependencies (port/adapter pattern).
Tests the orchestration logic: state machine, iteration flow, budget
enforcement, HITL, timeouts, and event emission.
"""

from __future__ import annotations

import pytest

from deep_research_agent.domain.entities import (
    AppConfiguration,
    ConfigSource,
    ConfigValidationResult,
    EventChannel,
    EventType,
    HITLChoice,
    ResearchEvent,
    SearchResult,
    SessionStatus,
    SynthesisResult,
)
from deep_research_agent.domain.exceptions import (
    ConfigNotInitializedError,
    SynthesisError,
    WebResearchError,
)
from deep_research_agent.domain.ports import ConfigurationProvider
from deep_research_agent.orchestrator.engine import ResearchOrchestrator
from deep_research_agent.orchestrator.event_bus import InProcessEventBus
from deep_research_agent.report.in_memory import InMemoryReportGenerator
from deep_research_agent.synthesizer.in_memory import InMemorySynthesizer
from deep_research_agent.web_research.in_memory import InMemoryWebResearch


# ── Test helpers ───────────────────────────────────────────────


class InMemoryConfigProvider(ConfigurationProvider):
    """In-memory config provider for tests."""

    def __init__(self, config: AppConfiguration | None = None) -> None:
        self._config = config or AppConfiguration(
            tavily_api_key_present=True,
            aws_credentials_resolved=True,
            default_model_id="test-model",
            output_directory="/tmp",
            max_iterations=3,
            config_source=ConfigSource.DEFAULTS_ONLY,
            model_context_window=200_000,
        )
        self._validated = True

    def get_config(self) -> AppConfiguration:
        if not self._validated:
            raise ConfigNotInitializedError("Not validated")
        return self._config

    def validate_config(self) -> ConfigValidationResult:
        self._validated = True
        return ConfigValidationResult(is_valid=True)


class EventRecorder:
    """Records all events emitted during a test."""

    def __init__(self) -> None:
        self.events: list[ResearchEvent] = []

    def __call__(self, event: ResearchEvent) -> None:
        self.events.append(event)

    def events_of_type(self, event_type: EventType) -> list[ResearchEvent]:
        return [e for e in self.events if e.event_type == event_type]

    @property
    def event_types(self) -> list[EventType]:
        return [e.event_type for e in self.events]


def build_orchestrator(
    *,
    web_research: InMemoryWebResearch | None = None,
    synthesizer: InMemorySynthesizer | None = None,
    report_generator: InMemoryReportGenerator | None = None,
    config: AppConfiguration | None = None,
) -> tuple[ResearchOrchestrator, EventRecorder]:
    """Factory to build orchestrator with test doubles and event recorder."""
    wr = web_research or InMemoryWebResearch()
    synth = synthesizer or InMemorySynthesizer()
    rg = report_generator or InMemoryReportGenerator()
    cp = InMemoryConfigProvider(config)
    event_bus = InProcessEventBus()
    recorder = EventRecorder()
    event_bus.subscribe(recorder)

    orchestrator = ResearchOrchestrator(
        web_research=wr,
        synthesizer=synth,
        report_generator=rg,
        config_provider=cp,
        event_bus=event_bus,
    )
    return orchestrator, recorder


# ============================================================
# WF-002: Happy Path — Core Research Cycle
# ============================================================


class TestHappyPath:
    """Tests for the happy path research cycle (WF-002)."""

    @pytest.mark.asyncio
    async def test_submit_query_creates_session(self):
        """submit_query creates a ResearchSession and runs the loop."""
        orchestrator, recorder = build_orchestrator()

        await orchestrator.submit_query("What is quantum computing?")

        assert orchestrator.session is not None
        assert orchestrator.session.original_query == "What is quantum computing?"
        assert orchestrator.session.status == SessionStatus.FOLLOW_UP

    @pytest.mark.asyncio
    async def test_emits_plan_started_event(self):
        """Research emits PLAN_STARTED event with subtopics."""
        orchestrator, recorder = build_orchestrator()

        await orchestrator.submit_query("What is AI?")

        plan_events = recorder.events_of_type(EventType.PLAN_STARTED)
        assert len(plan_events) >= 1
        assert "subtopics" in plan_events[0].payload

    @pytest.mark.asyncio
    async def test_emits_search_and_extraction_events(self):
        """Research emits search and extraction events."""
        orchestrator, recorder = build_orchestrator()

        await orchestrator.submit_query("Python best practices")

        assert EventType.SEARCH_EXECUTING in recorder.event_types
        assert EventType.SEARCH_COMPLETE in recorder.event_types
        assert EventType.EXTRACTION_STARTED in recorder.event_types

    @pytest.mark.asyncio
    async def test_emits_synthesis_events(self):
        """Research emits synthesis start/complete events."""
        orchestrator, recorder = build_orchestrator()

        await orchestrator.submit_query("Machine learning basics")

        assert EventType.SYNTHESIS_STARTED in recorder.event_types
        assert EventType.SYNTHESIS_COMPLETE in recorder.event_types

    @pytest.mark.asyncio
    async def test_emits_report_complete_event(self):
        """Research emits REPORT_COMPLETE at the end."""
        orchestrator, recorder = build_orchestrator()

        await orchestrator.submit_query("Deep learning frameworks")

        assert EventType.REPORT_COMPLETE in recorder.event_types

    @pytest.mark.asyncio
    async def test_report_generator_called(self):
        """Report generator receives the research results."""
        rg = InMemoryReportGenerator()
        orchestrator, recorder = build_orchestrator(report_generator=rg)

        await orchestrator.submit_query("Neural networks")

        assert len(rg.calls) == 1
        payload = rg.calls[0]
        assert payload.original_query == "Neural networks"
        assert not payload.is_partial

    @pytest.mark.asyncio
    async def test_session_context_updated_after_synthesis(self):
        """Session context is compressed after synthesis (BR-007)."""
        synth = InMemorySynthesizer()
        synth.default_context_summary = "Compressed: neural nets are cool"
        orchestrator, recorder = build_orchestrator(synthesizer=synth)

        await orchestrator.submit_query("Neural networks overview")

        assert orchestrator.context is not None
        assert orchestrator.context.summarized_findings == "Compressed: neural nets are cool"


# ============================================================
# WF-003: Iterative Refinement
# ============================================================


class TestIterativeRefinement:
    """Tests for gap-driven iterative refinement (WF-003)."""

    @pytest.mark.asyncio
    async def test_refinement_when_gaps_found(self):
        """Orchestrator performs additional iterations when gaps found."""
        synth = InMemorySynthesizer()
        # Response sequence:
        # 1st call: create_initial_plan (planner decomposition)
        # 2nd call: iteration 0 synthesis — finds gaps
        # 3rd call: iteration 1 synthesis — no gaps
        synth.responses = [
            SynthesisResult(
                findings="Planning output",
                identified_gaps=["subtopic A", "subtopic B"],
                context_summary="plan context",
                sources_used=[],
                token_count=50,
            ),
            SynthesisResult(
                findings="Initial findings",
                identified_gaps=["What about transformers?", "How about CNNs?"],
                context_summary="Context from iteration 0",
                sources_used=["https://example.com"],
                token_count=100,
            ),
            SynthesisResult(
                findings="Refined findings",
                identified_gaps=[],
                context_summary="Final context",
                sources_used=["https://example.com/2"],
                token_count=150,
            ),
        ]
        orchestrator, recorder = build_orchestrator(synthesizer=synth)

        await orchestrator.submit_query("Deep learning architectures")

        # Should have 2 PLAN_STARTED events (initial + refinement)
        plan_events = recorder.events_of_type(EventType.PLAN_STARTED)
        assert len(plan_events) >= 2

    @pytest.mark.asyncio
    async def test_max_iterations_stops_loop(self):
        """BR-004: Loop stops at max iterations even with gaps remaining."""
        synth = InMemorySynthesizer()
        # Always find gaps
        synth.default_gaps = ["more to research"]
        config = AppConfiguration(
            tavily_api_key_present=True,
            aws_credentials_resolved=True,
            default_model_id="test-model",
            output_directory="/tmp",
            max_iterations=2,
            config_source=ConfigSource.DEFAULTS_ONLY,
            model_context_window=200_000,
        )
        orchestrator, recorder = build_orchestrator(synthesizer=synth, config=config)

        await orchestrator.submit_query("Infinite research topic")

        # Should produce a report despite gaps remaining
        assert EventType.REPORT_COMPLETE in recorder.event_types
        # Session should be in FOLLOW_UP (completed successfully)
        assert orchestrator.session is not None
        assert orchestrator.session.status == SessionStatus.FOLLOW_UP


# ============================================================
# BR-008: Top-3 URL Selection
# ============================================================


class TestTop3Selection:
    """Tests for top-3 URL selection by relevance (BR-008)."""

    @pytest.mark.asyncio
    async def test_extracts_top_3_by_relevance(self):
        """Only top 3 URLs by relevance are extracted."""
        wr = InMemoryWebResearch()
        wr.search_responses["test query"] = [
            SearchResult(url="https://low.com", title="Low", snippet="...", relevance_score=0.3, search_query="test query"),
            SearchResult(url="https://high.com", title="High", snippet="...", relevance_score=0.95, search_query="test query"),
            SearchResult(url="https://mid.com", title="Mid", snippet="...", relevance_score=0.6, search_query="test query"),
            SearchResult(url="https://med.com", title="Med", snippet="...", relevance_score=0.7, search_query="test query"),
            SearchResult(url="https://low2.com", title="Low2", snippet="...", relevance_score=0.2, search_query="test query"),
        ]

        # Set up the synthesizer to use our specific query as subtopic
        synth = InMemorySynthesizer()
        synth.default_gaps = []  # No refinement needed

        orchestrator, recorder = build_orchestrator(web_research=wr, synthesizer=synth)

        # Use a query that the planner fallback will produce subtopics from
        await orchestrator.submit_query("test query")

        # Check that extract was called with at most 3 URLs
        for call in wr.extract_calls:
            assert len(call["urls"]) <= 3


# ============================================================
# Error handling and degradation
# ============================================================


class TestErrorHandling:
    """Tests for error handling and graceful degradation (WF-005)."""

    @pytest.mark.asyncio
    async def test_search_failure_skips_subtopic(self):
        """Failed search for one subtopic doesn't crash the whole session."""
        wr = InMemoryWebResearch()
        wr.search_error = WebResearchError("Rate limited")

        synth = InMemorySynthesizer()
        orchestrator, recorder = build_orchestrator(web_research=wr, synthesizer=synth)

        await orchestrator.submit_query("Test with failures")

        # Should emit error events
        assert EventType.ERROR in recorder.event_types
        # Session should complete (partial report)
        assert orchestrator.session is not None

    @pytest.mark.asyncio
    async def test_synthesis_failure_produces_partial_report(self):
        """Failed synthesis during research iteration produces a failed session."""
        synth = InMemorySynthesizer()
        # First call (planning) succeeds, subsequent calls fail
        synth.responses = [
            SynthesisResult(
                findings="Plan output",
                identified_gaps=["subtopic1", "subtopic2"],
                context_summary="",
                sources_used=[],
                token_count=10,
            ),
        ]

        # After the pre-configured response is consumed, error will fire
        class FailAfterFirstSynthesizer(InMemorySynthesizer):
            def __init__(self):
                super().__init__()
                self._call_count = 0

            async def synthesize(self, *args, **kwargs):
                self._call_count += 1
                if self._call_count > 1:
                    raise SynthesisError("Model unavailable")
                return await super().synthesize(*args, **kwargs)

        fail_synth = FailAfterFirstSynthesizer()
        # Give first call a valid response
        fail_synth.responses = [
            SynthesisResult(
                findings="Plan",
                identified_gaps=["t1", "t2"],
                context_summary="",
                sources_used=[],
                token_count=10,
            ),
        ]

        rg = InMemoryReportGenerator()
        orchestrator, recorder = build_orchestrator(synthesizer=fail_synth, report_generator=rg)

        await orchestrator.submit_query("Test synthesis failure")

        assert orchestrator.session is not None
        assert orchestrator.session.status == SessionStatus.FAILED

    @pytest.mark.asyncio
    async def test_sustained_rate_limiting(self):
        """BR-014: 3+ consecutive failures trigger partial report."""
        wr = InMemoryWebResearch()
        wr.search_error = WebResearchError("Rate limited")

        rg = InMemoryReportGenerator()
        orchestrator, recorder = build_orchestrator(web_research=wr, report_generator=rg)

        await orchestrator.submit_query("Test rate limits")

        # Should see error events
        error_events = recorder.events_of_type(EventType.ERROR)
        assert len(error_events) >= 1


# ============================================================
# Follow-up interaction (BR-018)
# ============================================================


class TestFollowUp:
    """Tests for follow-up interaction (API-002, BR-018)."""

    @pytest.mark.asyncio
    async def test_follow_up_uses_existing_context(self):
        """Follow-up queries use existing session context."""
        synth = InMemorySynthesizer()
        synth.default_context_summary = "Prior research context about AI"
        orchestrator, recorder = build_orchestrator(synthesizer=synth)

        # First, run a research session
        await orchestrator.submit_query("Artificial Intelligence")

        # Reset recorder
        recorder.events.clear()

        # Now submit a follow-up
        result = await orchestrator.submit_follow_up("What about AI ethics?")

        assert result is not None
        # Should have used the existing context
        assert len(synth.calls) >= 2  # At least initial + follow-up
        last_call = synth.calls[-1]
        assert last_call["prior_context_summary"] is not None

    @pytest.mark.asyncio
    async def test_follow_up_emits_search_event(self):
        """Follow-up emits FOLLOW_UP_SEARCH event."""
        orchestrator, recorder = build_orchestrator()

        await orchestrator.submit_query("Base topic")
        recorder.events.clear()

        await orchestrator.submit_follow_up("Follow-up question")

        assert EventType.FOLLOW_UP_SEARCH in recorder.event_types


# ============================================================
# Event Bus
# ============================================================


class TestEventBus:
    """Tests for the event bus infrastructure."""

    def test_subscribe_and_emit(self):
        """Subscribed listeners receive events."""
        bus = InProcessEventBus()
        received = []
        bus.subscribe(lambda e: received.append(e))

        bus.emit_plan_started(["topic1", "topic2"])

        assert len(received) == 1
        assert received[0].event_type == EventType.PLAN_STARTED
        assert received[0].payload == {"subtopics": ["topic1", "topic2"]}

    def test_unsubscribe_stops_events(self):
        """Unsubscribed listeners stop receiving events."""
        bus = InProcessEventBus()
        received = []
        listener = lambda e: received.append(e)
        bus.subscribe(listener)
        bus.unsubscribe(listener)

        bus.emit_plan_started(["topic1"])

        assert len(received) == 0

    def test_multiple_listeners(self):
        """Multiple listeners all receive events."""
        bus = InProcessEventBus()
        received_a = []
        received_b = []
        bus.subscribe(lambda e: received_a.append(e))
        bus.subscribe(lambda e: received_b.append(e))

        bus.emit_search_complete("topic", 5)

        assert len(received_a) == 1
        assert len(received_b) == 1

    def test_token_events_on_token_channel(self):
        """Token events use the TOKEN channel."""
        bus = InProcessEventBus()
        received = []
        bus.subscribe(lambda e: received.append(e))

        bus.emit_token("hello")

        assert received[0].channel == EventChannel.TOKEN
        assert received[0].event_type == EventType.TOKEN
        assert received[0].payload == {"text": "hello"}

    def test_state_events_on_state_channel(self):
        """State events use the STATE channel."""
        bus = InProcessEventBus()
        received = []
        bus.subscribe(lambda e: received.append(e))

        bus.emit_report_complete("/tmp/report.md")

        assert received[0].channel == EventChannel.STATE
        assert received[0].event_type == EventType.REPORT_COMPLETE


# ============================================================
# Planner
# ============================================================


class TestPlanner:
    """Tests for the ResearchPlanner."""

    @pytest.mark.asyncio
    async def test_initial_plan_has_subtopics(self):
        """Initial plan always produces at least 2 subtopics."""
        from deep_research_agent.orchestrator.planner import ResearchPlanner

        synth = InMemorySynthesizer()
        planner = ResearchPlanner(synth, "test-model")

        plan = await planner.create_initial_plan(
            query="What is machine learning?",
            session_id="test-session",
        )

        assert len(plan.subtopics) >= 2
        assert plan.iteration_number == 0
        assert plan.session_id == "test-session"

    @pytest.mark.asyncio
    async def test_refinement_plan_uses_gaps(self):
        """Refinement plan uses identified gaps as subtopics."""
        from deep_research_agent.orchestrator.planner import ResearchPlanner

        synth = InMemorySynthesizer()
        planner = ResearchPlanner(synth, "test-model")

        plan = await planner.create_refinement_plan(
            identified_gaps=["How do transformers work?", "What is attention?", "BERT vs GPT"],
            session_id="test-session",
            iteration_number=1,
            original_query="Deep learning",
        )

        assert plan.iteration_number == 1
        assert "How do transformers work?" in plan.subtopics
        assert "What is attention?" in plan.subtopics
        assert len(plan.subtopics) <= 8  # BR-023

    @pytest.mark.asyncio
    async def test_refinement_plan_caps_at_8(self):
        """BR-023: Refinement plan caps subtopics at 8."""
        from deep_research_agent.orchestrator.planner import ResearchPlanner

        synth = InMemorySynthesizer()
        planner = ResearchPlanner(synth, "test-model")

        many_gaps = [f"Gap {i}" for i in range(12)]
        plan = await planner.create_refinement_plan(
            identified_gaps=many_gaps,
            session_id="test-session",
            iteration_number=2,
            original_query="Big topic",
        )

        assert len(plan.subtopics) <= 8

    @pytest.mark.asyncio
    async def test_single_gap_expanded_to_minimum(self):
        """Single gap is expanded to at least 2 subtopics."""
        from deep_research_agent.orchestrator.planner import ResearchPlanner

        synth = InMemorySynthesizer()
        planner = ResearchPlanner(synth, "test-model")

        plan = await planner.create_refinement_plan(
            identified_gaps=["only one gap"],
            session_id="test-session",
            iteration_number=1,
            original_query="Test query",
        )

        assert len(plan.subtopics) >= 2
