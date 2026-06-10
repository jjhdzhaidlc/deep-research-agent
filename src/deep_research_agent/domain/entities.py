"""Domain entities (ENT-001 through ENT-014).

All entities are implemented as dataclasses, matching the entity schemas
from the functional design.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


# ============================================================
# Enums
# ============================================================


class CLIState(str, Enum):
    """ENT-001: CLISession state machine states."""

    INITIALIZING = "INITIALIZING"
    WAITING_FOR_QUERY = "WAITING_FOR_QUERY"
    RESEARCHING = "RESEARCHING"
    WAITING_FOR_INPUT = "WAITING_FOR_INPUT"
    REPORTING = "REPORTING"
    FOLLOW_UP = "FOLLOW_UP"
    EXIT = "EXIT"


class SessionStatus(str, Enum):
    """ENT-002: ResearchSession status states."""

    PLANNING = "PLANNING"
    RESEARCHING = "RESEARCHING"
    SYNTHESIZING = "SYNTHESIZING"
    GAP_ANALYZING = "GAP_ANALYZING"
    REPORTING = "REPORTING"
    FOLLOW_UP = "FOLLOW_UP"
    COMPLETE = "COMPLETE"
    FAILED = "FAILED"
    TIMED_OUT = "TIMED_OUT"


class IterationStatus(str, Enum):
    """ENT-004: ResearchIteration status states."""

    PENDING = "PENDING"
    SEARCHING = "SEARCHING"
    EXTRACTING = "EXTRACTING"
    SYNTHESIZING = "SYNTHESIZING"
    GAP_ANALYZED = "GAP_ANALYZED"
    COMPLETE = "COMPLETE"
    FAILED = "FAILED"


class OperationType(str, Enum):
    """ENT-008: WebResearchRequest operation types."""

    SEARCH = "SEARCH"
    EXTRACT = "EXTRACT"
    CRAWL = "CRAWL"


class ExtractionMethod(str, Enum):
    """ENT-007: ExtractedContent extraction method."""

    EXTRACT = "EXTRACT"
    CRAWL = "CRAWL"


class ConfigSource(str, Enum):
    """ENT-013: Configuration source."""

    FILE_HOME = "FILE_HOME"
    FILE_PROJECT = "FILE_PROJECT"
    DEFAULTS_ONLY = "DEFAULTS_ONLY"


class HITLChoice(str, Enum):
    """Choices for human-in-the-loop responses."""

    CONTINUE = "continue"
    SKIP = "skip"
    ABORT = "abort"


class EventChannel(str, Enum):
    """API-008: Event stream channels."""

    STATE = "state"
    TOKEN = "token"


class EventType(str, Enum):
    """API-008: Event types."""

    # Channel 1: State Transitions
    PLAN_STARTED = "PLAN_STARTED"
    SEARCH_EXECUTING = "SEARCH_EXECUTING"
    SEARCH_COMPLETE = "SEARCH_COMPLETE"
    EXTRACTION_STARTED = "EXTRACTION_STARTED"
    EXTRACTION_COMPLETE = "EXTRACTION_COMPLETE"
    SYNTHESIS_STARTED = "SYNTHESIS_STARTED"
    SYNTHESIS_COMPLETE = "SYNTHESIS_COMPLETE"
    CRAWL_STARTED = "CRAWL_STARTED"
    CRAWL_COMPLETE = "CRAWL_COMPLETE"
    FOLLOW_UP_SEARCH = "FOLLOW_UP_SEARCH"
    HITL_REQUEST = "HITL_REQUEST"
    ITERATION_COMPLETE = "ITERATION_COMPLETE"
    REPORT_COMPLETE = "REPORT_COMPLETE"
    ERROR = "ERROR"
    TIMEOUT = "TIMEOUT"
    # Channel 2: Token Stream
    TOKEN = "TOKEN"
    TOKEN_STREAM_END = "TOKEN_STREAM_END"


# ============================================================
# Helper functions
# ============================================================


def _new_id() -> str:
    """Generate a new UUID string."""
    return str(uuid.uuid4())


def _now() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


# ============================================================
# ENT-001: CLISession
# ============================================================


@dataclass
class CLISession:
    """Represents the current CLI process lifecycle.

    Tracks the I/O state machine position.
    One session exists per process invocation.
    """

    session_id: str = field(default_factory=_new_id)
    current_state: CLIState = CLIState.INITIALIZING
    started_at: datetime = field(default_factory=_now)
    is_streaming: bool = False


# ============================================================
# ENT-002: ResearchSession
# ============================================================


@dataclass
class ResearchSession:
    """Represents an active research engagement.

    Holds accumulated context, iteration history, and follow-up state.
    Discarded when the CLI exits.
    """

    session_id: str = field(default_factory=_new_id)
    original_query: str = ""
    current_iteration: int = 0
    max_iterations: int = 3
    status: SessionStatus = SessionStatus.PLANNING
    started_at: datetime = field(default_factory=_now)
    completed_at: Optional[datetime] = None
    time_budget_ms: int = 300_000  # 5 minutes


# ============================================================
# ENT-003: ResearchPlan
# ============================================================


@dataclass
class ResearchPlan:
    """A decomposition of the user query into subtopics for a given iteration."""

    plan_id: str = field(default_factory=_new_id)
    session_id: str = ""
    iteration_number: int = 0
    subtopics: list[str] = field(default_factory=list)
    source_gaps: Optional[list[str]] = None
    created_at: datetime = field(default_factory=_now)


# ============================================================
# ENT-004: ResearchIteration
# ============================================================


@dataclass
class ResearchIteration:
    """Tracks one pass through the search-extract-synthesize cycle."""

    iteration_id: str = field(default_factory=_new_id)
    session_id: str = ""
    iteration_number: int = 0
    plan_id: str = ""
    subtopics_researched: list[str] = field(default_factory=list)
    search_results_count: int = 0
    extractions_count: int = 0
    findings_summary: str = ""
    identified_gaps: list[str] = field(default_factory=list)
    context_token_usage: int = 0
    status: IterationStatus = IterationStatus.PENDING
    started_at: datetime = field(default_factory=_now)
    completed_at: Optional[datetime] = None


# ============================================================
# ENT-005: SessionContext
# ============================================================


@dataclass
class SourceReference:
    """A source reference in the session context."""

    url: str
    title: str
    relevance_score: float
    iteration_found: int


@dataclass
class SessionContext:
    """The compressed working memory that stays within context window limits."""

    session_id: str = ""
    summarized_findings: str = ""
    sources_registry: list[SourceReference] = field(default_factory=list)
    total_token_estimate: int = 0
    model_window_limit: int = 200_000
    budget_percentage: float = 0.8


# ============================================================
# ENT-006: SearchResult
# ============================================================


@dataclass
class SearchResult:
    """A single result returned from a web search."""

    url: str = ""
    title: str = ""
    snippet: str = ""
    relevance_score: float = 0.0
    search_query: str = ""


# ============================================================
# ENT-007: ExtractedContent
# ============================================================


@dataclass
class ExtractedContent:
    """Full content retrieved from a specific URL."""

    source_url: str = ""
    content: str = ""
    content_length: int = 0
    extraction_method: ExtractionMethod = ExtractionMethod.EXTRACT
    extracted_at: datetime = field(default_factory=_now)


# ============================================================
# ENT-008: WebResearchRequest
# ============================================================


@dataclass
class WebResearchRequest:
    """A request to the Web Research Provider."""

    request_id: str = field(default_factory=_new_id)
    operation_type: OperationType = OperationType.SEARCH
    query: Optional[str] = None
    urls: Optional[list[str]] = None
    crawl_url: Optional[str] = None
    max_results: int = 10
    max_crawl_pages: int = 5


# ============================================================
# ENT-009: SynthesisRequest
# ============================================================


@dataclass
class ContentItem:
    """A content item for synthesis."""

    source_url: str
    content: str
    relevance_score: float


@dataclass
class SynthesisRequest:
    """A request to synthesize content."""

    request_id: str = field(default_factory=_new_id)
    raw_content: list[ContentItem] = field(default_factory=list)
    prior_context_summary: Optional[str] = None
    original_query: str = ""
    subtopics: list[str] = field(default_factory=list)
    synthesis_instructions: str = ""
    model_id: str = "anthropic.claude-3-5-sonnet-20241022-v2:0"
    max_tokens: int = 4096
    stream: bool = True


# ============================================================
# ENT-010: SynthesisResult
# ============================================================


@dataclass
class SynthesisResult:
    """The output of a synthesis operation."""

    result_id: str = field(default_factory=_new_id)
    request_id: str = ""
    findings: str = ""
    identified_gaps: list[str] = field(default_factory=list)
    context_summary: str = ""
    sources_used: list[str] = field(default_factory=list)
    token_count: int = 0


# ============================================================
# ENT-011: ResearchReport
# ============================================================


@dataclass
class SubtopicFinding:
    """A finding organized by subtopic."""

    subtopic_title: str
    content: str
    sources: list[str]


@dataclass
class Citation:
    """A source citation with relevance context."""

    url: str
    title: str
    relevance_context: str


@dataclass
class ResearchReport:
    """The final structured Markdown report."""

    report_id: str = field(default_factory=_new_id)
    session_id: str = ""
    original_query: str = ""
    executive_summary: str = ""
    methodology: str = ""
    findings_by_subtopic: list[SubtopicFinding] = field(default_factory=list)
    key_takeaways: list[str] = field(default_factory=list)
    source_citations: list[Citation] = field(default_factory=list)
    remaining_gaps: list[str] = field(default_factory=list)
    is_partial: bool = False


# ============================================================
# ENT-012: ReportMetadata
# ============================================================


@dataclass
class ReportMetadata:
    """File-level metadata for the report output."""

    report_id: str = ""
    filename: str = ""
    output_directory: str = "."
    file_path: str = ""
    written_at: datetime = field(default_factory=_now)
    file_size_bytes: int = 0
    query_slug: str = ""


# ============================================================
# ENT-013: AppConfiguration
# ============================================================


@dataclass
class AppConfiguration:
    """The resolved set of runtime settings."""

    tavily_api_key_present: bool = False
    aws_credentials_resolved: bool = False
    default_model_id: str = "anthropic.claude-3-5-sonnet-20241022-v2:0"
    output_directory: str = "."
    max_iterations: int = 3
    config_file_path: Optional[str] = None
    config_source: ConfigSource = ConfigSource.DEFAULTS_ONLY
    model_context_window: int = 200_000


# ============================================================
# ENT-014: ConfigValidationResult
# ============================================================


@dataclass
class ErrorMessage:
    """Structured error message (BR-017 format)."""

    what: str
    cause: str
    fix: str


@dataclass
class InvalidField:
    """An invalid configuration field."""

    field_name: str
    provided_value_type: str
    expected_format: str
    error_message: str


@dataclass
class ConfigValidationResult:
    """The outcome of startup configuration validation."""

    is_valid: bool = False
    missing_credentials: list[str] = field(default_factory=list)
    invalid_fields: list[InvalidField] = field(default_factory=list)
    error_messages: list[ErrorMessage] = field(default_factory=list)
    validated_at: datetime = field(default_factory=_now)


# ============================================================
# API-008: ResearchEvent
# ============================================================


@dataclass
class ResearchEvent:
    """A streaming event from the Orchestrator to the CLI."""

    channel: EventChannel = EventChannel.STATE
    event_type: EventType = EventType.PLAN_STARTED
    payload: dict = field(default_factory=dict)
    timestamp: datetime = field(default_factory=_now)
