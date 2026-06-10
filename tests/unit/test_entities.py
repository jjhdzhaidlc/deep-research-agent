"""Unit tests for domain entities (ENT-001 through ENT-014)."""

import uuid
from datetime import datetime, timezone

from deep_research_agent.domain.entities import (
    AppConfiguration,
    CLISession,
    CLIState,
    Citation,
    ConfigSource,
    ConfigValidationResult,
    ContentItem,
    ErrorMessage,
    EventChannel,
    EventType,
    ExtractedContent,
    ExtractionMethod,
    HITLChoice,
    InvalidField,
    IterationStatus,
    OperationType,
    ReportMetadata,
    ResearchEvent,
    ResearchIteration,
    ResearchPlan,
    ResearchReport,
    ResearchSession,
    SearchResult,
    SessionContext,
    SessionStatus,
    SourceReference,
    SubtopicFinding,
    SynthesisRequest,
    SynthesisResult,
    WebResearchRequest,
)


class TestCLISession:
    """ENT-001: CLISession entity tests."""

    def test_default_creation(self):
        session = CLISession()
        assert session.current_state == CLIState.INITIALIZING
        assert session.is_streaming is False
        assert session.session_id is not None
        # Validate UUID format
        uuid.UUID(session.session_id)

    def test_state_values(self):
        """All defined states exist."""
        assert CLIState.INITIALIZING == "INITIALIZING"
        assert CLIState.WAITING_FOR_QUERY == "WAITING_FOR_QUERY"
        assert CLIState.RESEARCHING == "RESEARCHING"
        assert CLIState.WAITING_FOR_INPUT == "WAITING_FOR_INPUT"
        assert CLIState.REPORTING == "REPORTING"
        assert CLIState.FOLLOW_UP == "FOLLOW_UP"
        assert CLIState.EXIT == "EXIT"


class TestResearchSession:
    """ENT-002: ResearchSession entity tests."""

    def test_default_creation(self):
        session = ResearchSession(original_query="test query")
        assert session.original_query == "test query"
        assert session.current_iteration == 0
        assert session.max_iterations == 3
        assert session.status == SessionStatus.PLANNING
        assert session.time_budget_ms == 300_000
        assert session.completed_at is None

    def test_status_values(self):
        """All defined statuses exist."""
        expected = [
            "PLANNING", "RESEARCHING", "SYNTHESIZING", "GAP_ANALYZING",
            "REPORTING", "FOLLOW_UP", "COMPLETE", "FAILED", "TIMED_OUT",
        ]
        for status in expected:
            assert SessionStatus(status) is not None


class TestResearchPlan:
    """ENT-003: ResearchPlan entity tests."""

    def test_default_creation(self):
        plan = ResearchPlan(
            session_id="test-session",
            subtopics=["topic1", "topic2", "topic3"],
        )
        assert plan.iteration_number == 0
        assert len(plan.subtopics) == 3
        assert plan.source_gaps is None

    def test_refinement_plan(self):
        plan = ResearchPlan(
            session_id="test-session",
            iteration_number=1,
            subtopics=["refined-topic"],
            source_gaps=["what is X?", "how does Y work?"],
        )
        assert plan.iteration_number == 1
        assert plan.source_gaps is not None
        assert len(plan.source_gaps) == 2


class TestResearchIteration:
    """ENT-004: ResearchIteration entity tests."""

    def test_default_creation(self):
        iteration = ResearchIteration(
            session_id="test-session",
            plan_id="test-plan",
        )
        assert iteration.status == IterationStatus.PENDING
        assert iteration.search_results_count == 0
        assert iteration.extractions_count == 0
        assert iteration.completed_at is None


class TestSessionContext:
    """ENT-005: SessionContext entity tests."""

    def test_default_creation(self):
        ctx = SessionContext(session_id="test-session")
        assert ctx.summarized_findings == ""
        assert ctx.sources_registry == []
        assert ctx.total_token_estimate == 0
        assert ctx.model_window_limit == 200_000
        assert ctx.budget_percentage == 0.8

    def test_budget_calculation(self):
        ctx = SessionContext(
            session_id="test-session",
            model_window_limit=200_000,
            budget_percentage=0.8,
        )
        max_tokens = int(ctx.model_window_limit * ctx.budget_percentage)
        assert max_tokens == 160_000

    def test_source_reference(self):
        ref = SourceReference(
            url="https://example.com",
            title="Example",
            relevance_score=0.9,
            iteration_found=0,
        )
        assert ref.url == "https://example.com"
        assert ref.relevance_score == 0.9


class TestSearchResult:
    """ENT-006: SearchResult entity tests."""

    def test_creation(self):
        result = SearchResult(
            url="https://example.com/article",
            title="An Article",
            snippet="This is a snippet...",
            relevance_score=0.85,
            search_query="test search",
        )
        assert result.relevance_score == 0.85
        assert result.url.startswith("https://")


class TestExtractedContent:
    """ENT-007: ExtractedContent entity tests."""

    def test_creation(self):
        content = ExtractedContent(
            source_url="https://example.com",
            content="Full page content here...",
            content_length=24,
            extraction_method=ExtractionMethod.EXTRACT,
        )
        assert content.extraction_method == ExtractionMethod.EXTRACT
        assert content.content_length == 24


class TestWebResearchRequest:
    """ENT-008: WebResearchRequest entity tests."""

    def test_search_request(self):
        req = WebResearchRequest(
            operation_type=OperationType.SEARCH,
            query="Python best practices",
        )
        assert req.operation_type == OperationType.SEARCH
        assert req.max_results == 10

    def test_extract_request(self):
        req = WebResearchRequest(
            operation_type=OperationType.EXTRACT,
            urls=["https://example.com"],
        )
        assert req.operation_type == OperationType.EXTRACT

    def test_crawl_request(self):
        req = WebResearchRequest(
            operation_type=OperationType.CRAWL,
            crawl_url="https://example.com",
            max_crawl_pages=3,
        )
        assert req.max_crawl_pages == 3
        assert req.max_crawl_pages <= 5  # BR-009 hard limit


class TestSynthesisRequest:
    """ENT-009: SynthesisRequest entity tests."""

    def test_creation(self):
        req = SynthesisRequest(
            raw_content=[
                ContentItem(
                    source_url="https://example.com",
                    content="Content...",
                    relevance_score=0.8,
                )
            ],
            original_query="test query",
            subtopics=["topic1"],
        )
        assert len(req.raw_content) == 1
        assert req.max_tokens == 4096
        assert req.stream is True


class TestSynthesisResult:
    """ENT-010: SynthesisResult entity tests."""

    def test_creation(self):
        result = SynthesisResult(
            findings="Synthesized findings...",
            identified_gaps=["What about X?"],
            context_summary="Compressed summary...",
            sources_used=["https://example.com"],
            token_count=500,
        )
        assert len(result.identified_gaps) == 1
        assert result.token_count == 500


class TestResearchReport:
    """ENT-011: ResearchReport entity tests."""

    def test_creation(self):
        report = ResearchReport(
            session_id="test-session",
            original_query="test query",
            executive_summary="Summary here...",
            methodology="Used X and Y...",
            findings_by_subtopic=[
                SubtopicFinding(
                    subtopic_title="Topic 1",
                    content="Finding content...",
                    sources=["https://example.com"],
                )
            ],
            key_takeaways=["Key insight 1"],
            source_citations=[
                Citation(
                    url="https://example.com",
                    title="Example",
                    relevance_context="Relevant because...",
                )
            ],
        )
        assert report.is_partial is False
        assert len(report.findings_by_subtopic) == 1
        assert len(report.key_takeaways) == 1


class TestAppConfiguration:
    """ENT-013: AppConfiguration entity tests."""

    def test_defaults(self):
        config = AppConfiguration()
        assert config.tavily_api_key_present is False
        assert config.aws_credentials_resolved is False
        assert config.default_model_id == "anthropic.claude-3-5-sonnet-20241022-v2:0"
        assert config.output_directory == "."
        assert config.max_iterations == 3
        assert config.model_context_window == 200_000
        assert config.config_source == ConfigSource.DEFAULTS_ONLY


class TestConfigValidationResult:
    """ENT-014: ConfigValidationResult entity tests."""

    def test_valid_config(self):
        result = ConfigValidationResult(is_valid=True)
        assert result.is_valid is True
        assert result.missing_credentials == []
        assert result.invalid_fields == []
        assert result.error_messages == []

    def test_invalid_config(self):
        result = ConfigValidationResult(
            is_valid=False,
            missing_credentials=["TAVILY_API_KEY"],
            error_messages=[
                ErrorMessage(
                    what="Missing Tavily API key",
                    cause="TAVILY_API_KEY environment variable is not set",
                    fix="Export TAVILY_API_KEY=<your-key> in your shell",
                )
            ],
        )
        assert result.is_valid is False
        assert len(result.missing_credentials) == 1


class TestResearchEvent:
    """API-008: ResearchEvent tests."""

    def test_state_event(self):
        event = ResearchEvent(
            channel=EventChannel.STATE,
            event_type=EventType.PLAN_STARTED,
            payload={"subtopics": ["topic1", "topic2"]},
        )
        assert event.channel == EventChannel.STATE
        assert event.event_type == EventType.PLAN_STARTED

    def test_token_event(self):
        event = ResearchEvent(
            channel=EventChannel.TOKEN,
            event_type=EventType.TOKEN,
            payload={"text": "Hello"},
        )
        assert event.channel == EventChannel.TOKEN
        assert event.payload["text"] == "Hello"

    def test_all_event_types_exist(self):
        """Verify all API-008 event types are defined."""
        state_events = [
            EventType.PLAN_STARTED, EventType.SEARCH_EXECUTING,
            EventType.SEARCH_COMPLETE, EventType.EXTRACTION_STARTED,
            EventType.EXTRACTION_COMPLETE, EventType.SYNTHESIS_STARTED,
            EventType.SYNTHESIS_COMPLETE, EventType.CRAWL_STARTED,
            EventType.CRAWL_COMPLETE, EventType.FOLLOW_UP_SEARCH,
            EventType.HITL_REQUEST, EventType.ITERATION_COMPLETE,
            EventType.REPORT_COMPLETE, EventType.ERROR, EventType.TIMEOUT,
        ]
        token_events = [EventType.TOKEN, EventType.TOKEN_STREAM_END]
        assert len(state_events) == 15
        assert len(token_events) == 2


class TestHITLChoice:
    """HITL choice enum tests."""

    def test_choices(self):
        assert HITLChoice.CONTINUE == "continue"
        assert HITLChoice.SKIP == "skip"
        assert HITLChoice.ABORT == "abort"
