"""Integration tests: Full flow with in-memory doubles.

Tests the complete system wired together — from CLI input through
orchestrator to report output — using test doubles for external services.
"""

from __future__ import annotations

import io

import pytest

from deep_research_agent.container import create_test_container
from deep_research_agent.domain.entities import (
    AppConfiguration,
    CLIState,
    ConfigSource,
    ConfigValidationResult,
    EventType,
    SessionStatus,
)
from deep_research_agent.domain.exceptions import ConfigNotInitializedError
from deep_research_agent.domain.ports import ConfigurationProvider
from deep_research_agent.orchestrator.event_bus import InProcessEventBus
from deep_research_agent.report.in_memory import InMemoryReportGenerator
from deep_research_agent.synthesizer.in_memory import InMemorySynthesizer
from deep_research_agent.web_research.in_memory import InMemoryWebResearch


# ── Test helpers ───────────────────────────────────────────────


class FailingConfigProvider(ConfigurationProvider):
    """Config provider that reports validation failure."""

    def get_config(self) -> AppConfiguration:
        raise ConfigNotInitializedError("Not validated")

    def validate_config(self) -> ConfigValidationResult:
        return ConfigValidationResult(
            is_valid=False,
            missing_credentials=["TAVILY_API_KEY"],
            error_messages=[
                __import__("deep_research_agent.domain.entities", fromlist=["ErrorMessage"]).ErrorMessage(
                    what="Missing API key",
                    cause="TAVILY_API_KEY not set",
                    fix="Export TAVILY_API_KEY=<your-key>",
                ),
            ],
        )


# ============================================================
# Happy Path Integration Tests
# ============================================================


class TestHappyPathFlow:
    """End-to-end flow with in-memory doubles."""

    @pytest.mark.asyncio
    async def test_full_research_session(self):
        """User submits query → research runs → report generated → exit."""
        input_text = "What is quantum computing?\nexit\n"
        input_stream = io.StringIO(input_text)
        output_stream = io.StringIO()

        components = create_test_container(
            input_stream=input_stream,
            output_stream=output_stream,
        )

        exit_code = await components.cli_controller.run()

        assert exit_code == 0
        output = output_stream.getvalue()
        # Should see welcome, research progress, report path, goodbye
        assert "Deep Research Agent" in output
        assert "Report saved" in output
        assert "Goodbye" in output

    @pytest.mark.asyncio
    async def test_research_with_follow_up(self):
        """User submits query, then asks a follow-up, then exits."""
        input_text = "What is AI?\nTell me about AI ethics\nexit\n"
        input_stream = io.StringIO(input_text)
        output_stream = io.StringIO()

        components = create_test_container(
            input_stream=input_stream,
            output_stream=output_stream,
        )

        exit_code = await components.cli_controller.run()

        assert exit_code == 0
        output = output_stream.getvalue()
        assert "Deep Research Agent" in output
        assert "Goodbye" in output

    @pytest.mark.asyncio
    async def test_exit_immediately(self):
        """User exits without submitting a query."""
        input_stream = io.StringIO("exit\n")
        output_stream = io.StringIO()

        components = create_test_container(
            input_stream=input_stream,
            output_stream=output_stream,
        )

        exit_code = await components.cli_controller.run()

        assert exit_code == 0
        output = output_stream.getvalue()
        assert "Deep Research Agent" in output
        assert "Goodbye" in output

    @pytest.mark.asyncio
    async def test_eof_exits_gracefully(self):
        """EOF (Ctrl+D) triggers clean exit."""
        input_stream = io.StringIO("")  # Empty = EOF immediately
        output_stream = io.StringIO()

        components = create_test_container(
            input_stream=input_stream,
            output_stream=output_stream,
        )

        exit_code = await components.cli_controller.run()

        assert exit_code == 0
        output = output_stream.getvalue()
        assert "Goodbye" in output


# ============================================================
# Validation Failure Tests
# ============================================================


class TestConfigFailure:
    """Tests for configuration validation failure at startup."""

    @pytest.mark.asyncio
    async def test_invalid_config_exits_with_code_1(self):
        """Failed config validation produces exit code 1."""
        input_stream = io.StringIO("")
        output_stream = io.StringIO()

        components = create_test_container(
            config_provider=FailingConfigProvider(),
            input_stream=input_stream,
            output_stream=output_stream,
        )

        exit_code = await components.cli_controller.run()

        assert exit_code == 1
        output = output_stream.getvalue()
        assert "Configuration validation failed" in output


# ============================================================
# Input Validation Tests
# ============================================================


class TestInputValidation:
    """Integration tests for input validation (BR-003)."""

    @pytest.mark.asyncio
    async def test_empty_query_stays_in_waiting(self):
        """Empty query shows error, stays in WAITING_FOR_QUERY."""
        input_text = "\nWhat is AI?\nexit\n"
        input_stream = io.StringIO(input_text)
        output_stream = io.StringIO()

        components = create_test_container(
            input_stream=input_stream,
            output_stream=output_stream,
        )

        exit_code = await components.cli_controller.run()

        assert exit_code == 0
        output = output_stream.getvalue()
        # Should have processed the valid query after the empty one
        assert "Report saved" in output

    @pytest.mark.asyncio
    async def test_single_char_query_shows_error(self):
        """Single-char query shows validation error."""
        input_text = "x\nWhat is AI?\nexit\n"
        input_stream = io.StringIO(input_text)
        output_stream = io.StringIO()

        components = create_test_container(
            input_stream=input_stream,
            output_stream=output_stream,
        )

        exit_code = await components.cli_controller.run()

        assert exit_code == 0
        output = output_stream.getvalue()
        assert "Invalid query" in output


# ============================================================
# Orchestrator Integration
# ============================================================


class TestOrchestratorIntegration:
    """Tests that CLI and orchestrator are correctly wired."""

    @pytest.mark.asyncio
    async def test_report_generator_receives_query(self):
        """Report generator receives the original query through the full stack."""
        input_text = "deep learning frameworks\nexit\n"
        input_stream = io.StringIO(input_text)
        output_stream = io.StringIO()

        rg = InMemoryReportGenerator()
        components = create_test_container(
            report_generator=rg,
            input_stream=input_stream,
            output_stream=output_stream,
        )

        await components.cli_controller.run()

        assert len(rg.calls) >= 1
        assert rg.calls[0].original_query == "deep learning frameworks"

    @pytest.mark.asyncio
    async def test_web_research_called_with_subtopics(self):
        """Web research provider is called during the research loop."""
        input_text = "Python web frameworks\nexit\n"
        input_stream = io.StringIO(input_text)
        output_stream = io.StringIO()

        wr = InMemoryWebResearch()
        components = create_test_container(
            web_research=wr,
            input_stream=input_stream,
            output_stream=output_stream,
        )

        await components.cli_controller.run()

        # Search should have been called at least once
        assert len(wr.search_calls) >= 1

    @pytest.mark.asyncio
    async def test_synthesizer_called_during_research(self):
        """Synthesizer is invoked during the research cycle."""
        input_text = "machine learning basics\nexit\n"
        input_stream = io.StringIO(input_text)
        output_stream = io.StringIO()

        synth = InMemorySynthesizer()
        components = create_test_container(
            synthesizer=synth,
            input_stream=input_stream,
            output_stream=output_stream,
        )

        await components.cli_controller.run()

        # Synthesizer should be called at least once (planning + synthesis)
        assert len(synth.calls) >= 1

    @pytest.mark.asyncio
    async def test_event_bus_delivers_events_to_renderer(self):
        """Events from orchestrator reach the CLI renderer."""
        input_text = "test event delivery\nexit\n"
        input_stream = io.StringIO(input_text)
        output_stream = io.StringIO()

        components = create_test_container(
            input_stream=input_stream,
            output_stream=output_stream,
        )

        await components.cli_controller.run()

        output = output_stream.getvalue()
        # Should see search and synthesis progress
        assert "subtopics" in output.lower() or "Searching" in output or "Planning" in output


# ============================================================
# Container Wiring Tests
# ============================================================


class TestContainer:
    """Tests for the DI container itself."""

    def test_test_container_all_components_wired(self):
        """All components are non-None in the test container."""
        components = create_test_container()
        assert components.config_provider is not None
        assert components.web_research is not None
        assert components.synthesizer is not None
        assert components.report_generator is not None
        assert components.event_bus is not None
        assert components.orchestrator is not None
        assert components.cli_controller is not None

    def test_test_container_orchestrator_uses_injected_doubles(self):
        """Orchestrator uses the doubles injected into the container."""
        wr = InMemoryWebResearch()
        synth = InMemorySynthesizer()
        rg = InMemoryReportGenerator()

        components = create_test_container(
            web_research=wr,
            synthesizer=synth,
            report_generator=rg,
        )

        assert components.web_research is wr
        assert components.synthesizer is synth
        assert components.report_generator is rg
