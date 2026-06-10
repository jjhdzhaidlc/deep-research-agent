"""Unit tests for CLI Interface component (CMP-001, Layer 7).

Tests:
- CLIStateMachine state transitions (ENT-001)
- InputHandler validation (BR-003)
- StreamingRenderer event rendering (API-008)
- Error formatting (BR-017)
"""

from __future__ import annotations

import io

import pytest

from deep_research_agent.cli.error_formatter import (
    format_error,
    format_validation_errors,
)
from deep_research_agent.cli.input_handler import InputHandler
from deep_research_agent.cli.renderer import StreamingRenderer
from deep_research_agent.cli.state_machine import (
    CLIStateMachine,
    InvalidTransitionError,
)
from deep_research_agent.domain.entities import (
    CLIState,
    ConfigValidationResult,
    ErrorMessage,
    EventChannel,
    EventType,
    HITLChoice,
    ResearchEvent,
    _now,
)
from deep_research_agent.domain.exceptions import (
    InvalidQueryError,
    SynthesisError,
    WebResearchError,
)


# ============================================================
# CLIStateMachine (ENT-001)
# ============================================================


class TestCLIStateMachine:
    """Tests for the CLI state machine transitions."""

    def test_initial_state_is_initializing(self):
        sm = CLIStateMachine()
        assert sm.state == CLIState.INITIALIZING

    def test_config_valid_transitions_to_waiting(self):
        sm = CLIStateMachine()
        sm.config_valid()
        assert sm.state == CLIState.WAITING_FOR_QUERY

    def test_config_invalid_transitions_to_exit(self):
        sm = CLIStateMachine()
        sm.config_invalid()
        assert sm.state == CLIState.EXIT
        assert sm.is_terminal

    def test_query_submitted_transitions_to_researching(self):
        sm = CLIStateMachine()
        sm.config_valid()
        sm.query_submitted()
        assert sm.state == CLIState.RESEARCHING

    def test_hitl_request_transitions_to_waiting_for_input(self):
        sm = CLIStateMachine()
        sm.config_valid()
        sm.query_submitted()
        sm.hitl_request()
        assert sm.state == CLIState.WAITING_FOR_INPUT

    def test_hitl_response_transitions_to_researching(self):
        sm = CLIStateMachine()
        sm.config_valid()
        sm.query_submitted()
        sm.hitl_request()
        sm.hitl_response()
        assert sm.state == CLIState.RESEARCHING

    def test_hitl_abort_transitions_to_reporting(self):
        sm = CLIStateMachine()
        sm.config_valid()
        sm.query_submitted()
        sm.hitl_request()
        sm.hitl_abort()
        assert sm.state == CLIState.REPORTING

    def test_report_complete_transitions_to_reporting(self):
        sm = CLIStateMachine()
        sm.config_valid()
        sm.query_submitted()
        sm.report_complete()
        assert sm.state == CLIState.REPORTING

    def test_report_displayed_transitions_to_follow_up(self):
        sm = CLIStateMachine()
        sm.config_valid()
        sm.query_submitted()
        sm.report_complete()
        sm.report_displayed()
        assert sm.state == CLIState.FOLLOW_UP

    def test_follow_up_submitted_transitions_to_researching(self):
        sm = CLIStateMachine()
        sm.config_valid()
        sm.query_submitted()
        sm.report_complete()
        sm.report_displayed()
        sm.follow_up_submitted()
        assert sm.state == CLIState.RESEARCHING

    def test_exit_from_follow_up(self):
        sm = CLIStateMachine()
        sm.config_valid()
        sm.query_submitted()
        sm.report_complete()
        sm.report_displayed()
        sm.exit()
        assert sm.state == CLIState.EXIT
        assert sm.is_terminal

    def test_exit_from_waiting(self):
        sm = CLIStateMachine()
        sm.config_valid()
        sm.exit()
        assert sm.state == CLIState.EXIT

    def test_invalid_transition_raises_error(self):
        sm = CLIStateMachine()
        with pytest.raises(InvalidTransitionError) as exc_info:
            sm.query_submitted()  # Can't go directly from INITIALIZING to RESEARCHING
        assert exc_info.value.current == CLIState.INITIALIZING
        assert exc_info.value.target == CLIState.RESEARCHING

    def test_cannot_transition_from_exit(self):
        sm = CLIStateMachine()
        sm.config_invalid()
        assert sm.is_terminal
        with pytest.raises(InvalidTransitionError):
            sm.config_valid()

    def test_can_transition_check(self):
        sm = CLIStateMachine()
        assert sm.can_transition(CLIState.WAITING_FOR_QUERY)
        assert sm.can_transition(CLIState.EXIT)
        assert not sm.can_transition(CLIState.RESEARCHING)
        assert not sm.can_transition(CLIState.FOLLOW_UP)

    def test_full_happy_path_transitions(self):
        """Full state machine path: init → query → research → report → follow-up → exit."""
        sm = CLIStateMachine()
        sm.config_valid()
        sm.query_submitted()
        sm.report_complete()
        sm.report_displayed()
        sm.follow_up_submitted()
        sm.report_complete()
        sm.report_displayed()
        sm.exit()
        assert sm.is_terminal


# ============================================================
# InputHandler (BR-003)
# ============================================================


class TestInputHandler:
    """Tests for input validation."""

    def setup_method(self):
        self.handler = InputHandler()

    # ── Query validation (BR-003) ──────────────────────────────

    def test_valid_query(self):
        result = self.handler.validate_query("What is machine learning?")
        assert result == "What is machine learning?"

    def test_query_strips_whitespace(self):
        result = self.handler.validate_query("  hello world  ")
        assert result == "hello world"

    def test_empty_query_raises(self):
        with pytest.raises(InvalidQueryError):
            self.handler.validate_query("")

    def test_whitespace_only_query_raises(self):
        with pytest.raises(InvalidQueryError):
            self.handler.validate_query("   \t\n  ")

    def test_single_char_query_raises(self):
        with pytest.raises(InvalidQueryError):
            self.handler.validate_query("a")

    def test_two_char_query_valid(self):
        result = self.handler.validate_query("AI")
        assert result == "AI"

    # ── Exit detection ─────────────────────────────────────────

    def test_exit_commands(self):
        assert self.handler.is_exit_command("exit")
        assert self.handler.is_exit_command("quit")
        assert self.handler.is_exit_command("q")
        assert self.handler.is_exit_command(":q")

    def test_exit_case_insensitive(self):
        assert self.handler.is_exit_command("EXIT")
        assert self.handler.is_exit_command("Quit")

    def test_exit_strips_whitespace(self):
        assert self.handler.is_exit_command("  exit  ")

    def test_non_exit_not_detected(self):
        assert not self.handler.is_exit_command("hello")
        assert not self.handler.is_exit_command("execute")
        assert not self.handler.is_exit_command("")

    # ── HITL response validation (BR-010) ──────────────────────

    def test_valid_hitl_choices(self):
        assert self.handler.validate_hitl_response("continue") == HITLChoice.CONTINUE
        assert self.handler.validate_hitl_response("skip") == HITLChoice.SKIP
        assert self.handler.validate_hitl_response("abort") == HITLChoice.ABORT

    def test_hitl_abbreviated_choices(self):
        assert self.handler.validate_hitl_response("c") == HITLChoice.CONTINUE
        assert self.handler.validate_hitl_response("s") == HITLChoice.SKIP
        assert self.handler.validate_hitl_response("a") == HITLChoice.ABORT

    def test_hitl_case_insensitive(self):
        assert self.handler.validate_hitl_response("CONTINUE") == HITLChoice.CONTINUE
        assert self.handler.validate_hitl_response("Skip") == HITLChoice.SKIP

    def test_hitl_invalid_choice_raises(self):
        with pytest.raises(ValueError, match="Invalid choice"):
            self.handler.validate_hitl_response("maybe")

    def test_hitl_empty_raises(self):
        with pytest.raises(ValueError):
            self.handler.validate_hitl_response("")

    # ── HITL with adjusted terms ───────────────────────────────

    def test_parse_hitl_continue_with_terms(self):
        choice, terms = self.handler.parse_hitl_with_terms("continue: machine learning basics")
        assert choice == HITLChoice.CONTINUE
        assert terms == "machine learning basics"

    def test_parse_hitl_skip_ignores_terms(self):
        choice, terms = self.handler.parse_hitl_with_terms("skip: some terms")
        assert choice == HITLChoice.SKIP
        assert terms is None

    def test_parse_hitl_simple_choice(self):
        choice, terms = self.handler.parse_hitl_with_terms("continue")
        assert choice == HITLChoice.CONTINUE
        assert terms is None

    def test_parse_hitl_abbreviated_with_terms(self):
        choice, terms = self.handler.parse_hitl_with_terms("c: better search terms")
        assert choice == HITLChoice.CONTINUE
        assert terms == "better search terms"


# ============================================================
# StreamingRenderer (API-008 consumer)
# ============================================================


class TestStreamingRenderer:
    """Tests for the streaming output renderer."""

    def _make_renderer(self) -> tuple[StreamingRenderer, io.StringIO]:
        buf = io.StringIO()
        renderer = StreamingRenderer(output=buf, use_color=False)
        return renderer, buf

    def test_render_welcome(self):
        renderer, buf = self._make_renderer()
        renderer.render_welcome()
        output = buf.getvalue()
        assert "Deep Research Agent" in output
        assert "exit" in output

    def test_render_plan_started_event(self):
        renderer, buf = self._make_renderer()
        event = ResearchEvent(
            channel=EventChannel.STATE,
            event_type=EventType.PLAN_STARTED,
            payload={"subtopics": ["topic1", "topic2", "topic3"]},
            timestamp=_now(),
        )
        renderer.render_event(event)
        output = buf.getvalue()
        assert "3 subtopics" in output

    def test_render_search_executing_event(self):
        renderer, buf = self._make_renderer()
        event = ResearchEvent(
            channel=EventChannel.STATE,
            event_type=EventType.SEARCH_EXECUTING,
            payload={"subtopic": "machine learning", "query": "machine learning"},
            timestamp=_now(),
        )
        renderer.render_event(event)
        output = buf.getvalue()
        assert "machine learning" in output
        assert "Searching" in output

    def test_render_search_complete_event(self):
        renderer, buf = self._make_renderer()
        event = ResearchEvent(
            channel=EventChannel.STATE,
            event_type=EventType.SEARCH_COMPLETE,
            payload={"subtopic": "AI", "result_count": 5},
            timestamp=_now(),
        )
        renderer.render_event(event)
        output = buf.getvalue()
        assert "5 results" in output

    def test_render_synthesis_started_event(self):
        renderer, buf = self._make_renderer()
        event = ResearchEvent(
            channel=EventChannel.STATE,
            event_type=EventType.SYNTHESIS_STARTED,
            payload={"iteration": 0},
            timestamp=_now(),
        )
        renderer.render_event(event)
        output = buf.getvalue()
        assert "Synthesizing" in output
        assert "iteration 0" in output

    def test_render_token_event(self):
        renderer, buf = self._make_renderer()
        event = ResearchEvent(
            channel=EventChannel.TOKEN,
            event_type=EventType.TOKEN,
            payload={"text": "Hello world"},
            timestamp=_now(),
        )
        renderer.render_event(event)
        output = buf.getvalue()
        assert "Hello world" in output

    def test_token_stream_end_adds_newline(self):
        renderer, buf = self._make_renderer()
        # Start token stream
        renderer.render_event(ResearchEvent(
            channel=EventChannel.TOKEN,
            event_type=EventType.TOKEN,
            payload={"text": "data"},
            timestamp=_now(),
        ))
        # End token stream
        renderer.render_event(ResearchEvent(
            channel=EventChannel.TOKEN,
            event_type=EventType.TOKEN_STREAM_END,
            payload={},
            timestamp=_now(),
        ))
        output = buf.getvalue()
        assert output.endswith("\n")

    def test_pause_streaming_blocks_events(self):
        renderer, buf = self._make_renderer()
        renderer.pause_streaming()
        event = ResearchEvent(
            channel=EventChannel.STATE,
            event_type=EventType.SEARCH_EXECUTING,
            payload={"subtopic": "test", "query": "test"},
            timestamp=_now(),
        )
        renderer.render_event(event)
        output = buf.getvalue()
        assert "Searching" not in output

    def test_resume_streaming_allows_events(self):
        renderer, buf = self._make_renderer()
        renderer.pause_streaming()
        renderer.resume_streaming()
        event = ResearchEvent(
            channel=EventChannel.STATE,
            event_type=EventType.PLAN_STARTED,
            payload={"subtopics": ["a", "b"]},
            timestamp=_now(),
        )
        renderer.render_event(event)
        output = buf.getvalue()
        assert "2 subtopics" in output

    def test_render_error(self):
        renderer, buf = self._make_renderer()
        renderer.render_error(
            what="Search failed",
            cause="API key invalid",
            fix="Check your TAVILY_API_KEY",
        )
        output = buf.getvalue()
        assert "Search failed" in output
        assert "API key invalid" in output
        assert "TAVILY_API_KEY" in output

    def test_render_report_path(self):
        renderer, buf = self._make_renderer()
        renderer.render_report_path("/tmp/2024-01-01_test-report.md")
        output = buf.getvalue()
        assert "Report saved" in output
        assert "/tmp/2024-01-01_test-report.md" in output

    def test_render_hitl_prompt(self):
        renderer, buf = self._make_renderer()
        renderer.render_hitl_prompt(
            prompt="Low confidence for subtopic: quantum computing",
            choices=["continue", "skip", "abort"],
        )
        output = buf.getvalue()
        assert "Input Required" in output
        assert "quantum computing" in output
        assert "continue" in output
        assert "skip" in output
        assert "abort" in output

    def test_render_iteration_complete_event(self):
        renderer, buf = self._make_renderer()
        event = ResearchEvent(
            channel=EventChannel.STATE,
            event_type=EventType.ITERATION_COMPLETE,
            payload={"iteration": 1, "next_action": "refine"},
            timestamp=_now(),
        )
        renderer.render_event(event)
        output = buf.getvalue()
        assert "Iteration 1" in output
        assert "refine" in output

    def test_render_timeout_event(self):
        renderer, buf = self._make_renderer()
        event = ResearchEvent(
            channel=EventChannel.STATE,
            event_type=EventType.TIMEOUT,
            payload={"elapsed_ms": 305000, "partial_report_path": "/tmp/report.md"},
            timestamp=_now(),
        )
        renderer.render_event(event)
        output = buf.getvalue()
        assert "Time budget" in output
        assert "305.0s" in output

    def test_render_goodbye(self):
        renderer, buf = self._make_renderer()
        renderer.render_goodbye()
        output = buf.getvalue()
        assert "Goodbye" in output


# ============================================================
# Error Formatting (BR-017)
# ============================================================


class TestErrorFormatting:
    """Tests for error formatting (BR-017: what/cause/fix)."""

    def test_format_invalid_query_error(self):
        err = InvalidQueryError("Query cannot be empty")
        result = format_error(err)
        assert "Invalid query" in result
        assert "Query cannot be empty" in result
        assert "2 non-whitespace" in result

    def test_format_web_research_error(self):
        err = WebResearchError("Rate limited")
        result = format_error(err)
        assert "Web research failed" in result
        assert "Rate limited" in result
        assert "TAVILY_API_KEY" in result

    def test_format_synthesis_error(self):
        err = SynthesisError("Model unavailable")
        result = format_error(err)
        assert "Synthesis failed" in result
        assert "Model unavailable" in result
        assert "AWS credentials" in result

    def test_format_unknown_error(self):
        err = RuntimeError("Something broke")
        result = format_error(err)
        assert "Unexpected error" in result
        assert "Something broke" in result

    def test_format_validation_errors(self):
        result = ConfigValidationResult(
            is_valid=False,
            missing_credentials=["TAVILY_API_KEY"],
            error_messages=[
                ErrorMessage(
                    what="Missing Tavily API key",
                    cause="TAVILY_API_KEY not set",
                    fix="Export TAVILY_API_KEY",
                ),
            ],
        )
        output = format_validation_errors(result)
        assert "Configuration validation failed" in output
        assert "Missing Tavily API key" in output
        assert "TAVILY_API_KEY not set" in output
        assert "Export TAVILY_API_KEY" in output

    def test_format_structured_error(self):
        from deep_research_agent.domain.exceptions import StructuredError

        err = WebResearchError(
            "Custom error",
            structured=StructuredError(
                what="Custom what",
                cause="Custom cause",
                fix="Custom fix",
            ),
        )
        result = format_error(err)
        assert "Custom what" in result
        assert "Custom cause" in result
        assert "Custom fix" in result
