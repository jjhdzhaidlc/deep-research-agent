"""CLI session controller.

Coordinates the state machine, renderer, input handler, and orchestrator
into a cohesive interactive session. This is the top-level CLI flow
that the entry point instantiates.
"""

from __future__ import annotations

import asyncio
import sys
from typing import TextIO

from ..domain.entities import (
    CLIState,
    ConfigValidationResult,
    EventChannel,
    EventType,
    ResearchEvent,
)
from ..domain.exceptions import InvalidQueryError
from ..domain.ports import ConfigurationProvider
from ..orchestrator.engine import ResearchOrchestrator
from ..orchestrator.event_bus import InProcessEventBus
from .error_formatter import format_error, format_validation_errors
from .input_handler import InputHandler
from .renderer import StreamingRenderer
from .state_machine import CLIStateMachine


class CLISessionController:
    """Top-level CLI controller for the deep research agent.

    Manages:
    - Configuration validation at startup
    - Research query submission loop
    - Event stream rendering
    - HITL interaction routing
    - Follow-up conversation
    - Clean exit with code 0
    """

    def __init__(
        self,
        orchestrator: ResearchOrchestrator,
        config_provider: ConfigurationProvider,
        event_bus: InProcessEventBus,
        input_stream: TextIO | None = None,
        output_stream: TextIO | None = None,
    ) -> None:
        self._orchestrator = orchestrator
        self._config_provider = config_provider
        self._event_bus = event_bus

        self._input = input_stream or sys.stdin
        self._output = output_stream or sys.stdout

        self._state_machine = CLIStateMachine()
        self._renderer = StreamingRenderer(
            output=self._output, use_color=self._output.isatty() if hasattr(self._output, "isatty") else False
        )
        self._input_handler = InputHandler()

        # Subscribe to events
        self._event_bus.subscribe(self._on_event)

    @property
    def state_machine(self) -> CLIStateMachine:
        """Access the CLI state machine (for testing)."""
        return self._state_machine

    @property
    def renderer(self) -> StreamingRenderer:
        """Access the renderer (for testing)."""
        return self._renderer

    async def run(self) -> int:
        """Run the full CLI session.

        Returns exit code (0 for success, 1 for config failure).
        """
        # WF-001: Startup & Initialization
        validation = self._config_provider.validate_config()

        if not validation.is_valid:
            self._state_machine.config_invalid()
            error_text = format_validation_errors(validation)
            self._renderer.render_error(
                what="Configuration validation failed",
                cause=f"{len(validation.missing_credentials)} credential(s) missing, {len(validation.invalid_fields)} invalid field(s)",
                fix="See details above and resolve all issues before retrying",
            )
            self._output.write(error_text + "\n")
            return 1

        self._state_machine.config_valid()
        self._renderer.render_welcome()

        # Main interaction loop
        while not self._state_machine.is_terminal:
            state = self._state_machine.state

            if state == CLIState.WAITING_FOR_QUERY:
                await self._handle_query_input()
            elif state == CLIState.FOLLOW_UP:
                await self._handle_follow_up_input()
            elif state == CLIState.WAITING_FOR_INPUT:
                await self._handle_hitl_input()
            else:
                # RESEARCHING, REPORTING handled via events
                break

        self._renderer.render_goodbye()
        return 0

    async def _handle_query_input(self) -> None:
        """Handle input in WAITING_FOR_QUERY state."""
        self._renderer.render_prompt()

        raw = self._read_line()
        if raw is None:
            # EOF (Ctrl+D)
            self._state_machine.exit()
            return

        if self._input_handler.is_exit_command(raw):
            self._state_machine.exit()
            return

        try:
            query = self._input_handler.validate_query(raw)
        except InvalidQueryError as e:
            error_text = format_error(e)
            self._output.write(error_text + "\n")
            return  # Stay in WAITING_FOR_QUERY

        # Transition to RESEARCHING and run
        self._state_machine.query_submitted()
        self._renderer.resume_streaming()

        try:
            await self._orchestrator.submit_query(query)
        except Exception as e:
            error_text = format_error(e)
            self._output.write(error_text + "\n")
            self._state_machine.exit()
            return

        # After research completes, transition to REPORTING then FOLLOW_UP
        if self._state_machine.state == CLIState.RESEARCHING:
            self._state_machine.report_complete()
            self._state_machine.report_displayed()

    async def _handle_follow_up_input(self) -> None:
        """Handle input in FOLLOW_UP state."""
        self._renderer.render_follow_up_prompt()

        raw = self._read_line()
        if raw is None:
            self._state_machine.exit()
            return

        if self._input_handler.is_exit_command(raw):
            self._state_machine.exit()
            return

        # Follow-up query (no minimum length requirement per BR-018)
        cleaned = raw.strip()
        if not cleaned:
            return  # Stay in FOLLOW_UP

        self._state_machine.follow_up_submitted()
        self._renderer.resume_streaming()

        try:
            await self._orchestrator.submit_follow_up(cleaned)
        except Exception as e:
            error_text = format_error(e)
            self._output.write(error_text + "\n")

        # Return to FOLLOW_UP state
        if self._state_machine.state == CLIState.RESEARCHING:
            self._state_machine.report_complete()
            self._state_machine.report_displayed()

    async def _handle_hitl_input(self) -> None:
        """Handle input in WAITING_FOR_INPUT state."""
        from ..domain.entities import HITLChoice

        raw = self._read_line()
        if raw is None:
            # EOF during HITL → abort
            self._orchestrator.submit_hitl_response(HITLChoice.ABORT)
            self._state_machine.hitl_abort()
            return

        try:
            choice, terms = self._input_handler.parse_hitl_with_terms(raw)
        except ValueError as e:
            self._output.write(str(e) + "\n")
            return  # Stay in WAITING_FOR_INPUT, re-prompt

        self._orchestrator.submit_hitl_response(choice, terms)

        if choice == HITLChoice.ABORT:
            self._state_machine.hitl_abort()
        else:
            self._state_machine.hitl_response()
            self._renderer.resume_streaming()

    def _on_event(self, event: ResearchEvent) -> None:
        """Handle events from the orchestrator."""
        # Special handling for HITL and report events
        if event.event_type == EventType.HITL_REQUEST:
            self._renderer.pause_streaming()
            if self._state_machine.can_transition(CLIState.WAITING_FOR_INPUT):
                self._state_machine.hitl_request()
            self._renderer.render_hitl_prompt(
                prompt=event.payload.get("prompt", ""),
                choices=event.payload.get("choices", []),
            )
            return

        if event.event_type == EventType.REPORT_COMPLETE:
            file_path = event.payload.get("file_path", "")
            self._renderer.render_report_path(file_path)
            return

        # All other events go through the standard renderer
        self._renderer.render_event(event)

    def _read_line(self) -> str | None:
        """Read a line from input. Returns None on EOF."""
        try:
            line = self._input.readline()
            if not line:
                return None
            return line.rstrip("\n")
        except (EOFError, KeyboardInterrupt):
            return None
