"""Streaming output renderer for the CLI (API-008 consumer).

Renders two channels:
- Channel 1 (State): Typed events rendered as progress indicators
- Channel 2 (Token): Raw LLM tokens rendered inline

Implements BR-016 (first output within 5s) via immediate status rendering.
"""

from __future__ import annotations

import sys
from io import TextIOBase
from typing import TextIO

from ..domain.entities import (
    CLIState,
    EventChannel,
    EventType,
    ResearchEvent,
)


# ANSI color codes for terminal rendering
class _Colors:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    CYAN = "\033[36m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    RED = "\033[31m"
    MAGENTA = "\033[35m"


class StreamingRenderer:
    """Renders research events to the terminal.

    Two-channel rendering:
    - State events: formatted as progress indicators with icons
    - Token events: raw text streamed inline during synthesis

    BR-011: Streaming stops when CLI enters WAITING_FOR_INPUT state.
    BR-016: First output rendered immediately upon receiving first event.
    """

    def __init__(self, output: TextIO | None = None, use_color: bool = True) -> None:
        self._output = output or sys.stdout
        self._use_color = use_color and hasattr(self._output, "isatty") and self._output.isatty()
        self._streaming_active = True
        self._in_token_stream = False

    @property
    def streaming_active(self) -> bool:
        """Whether streaming output is currently active."""
        return self._streaming_active

    def pause_streaming(self) -> None:
        """Pause streaming output (BR-011: during WAITING_FOR_INPUT)."""
        if self._in_token_stream:
            self._write("\n")
            self._in_token_stream = False
        self._streaming_active = False

    def resume_streaming(self) -> None:
        """Resume streaming output."""
        self._streaming_active = True

    def render_event(self, event: ResearchEvent) -> None:
        """Render a research event to the terminal.

        Routes to the appropriate renderer based on event channel.
        """
        if not self._streaming_active:
            return

        if event.channel == EventChannel.TOKEN:
            self._render_token_event(event)
        else:
            self._render_state_event(event)

    def render_welcome(self) -> None:
        """Render the welcome/ready message."""
        self._write_line("")
        self._write_line(self._colorize("Deep Research Agent v0.1.0", _Colors.BOLD))
        self._write_line(self._colorize("─" * 40, _Colors.DIM))
        self._write_line("Enter a research query to begin, or 'exit' to quit.")
        self._write_line("")

    def render_prompt(self, prompt_text: str = "research> ") -> None:
        """Render the input prompt."""
        self._write(self._colorize(prompt_text, _Colors.CYAN))
        self._flush()

    def render_follow_up_prompt(self) -> None:
        """Render the follow-up prompt."""
        self._write_line("")
        self._write_line(self._colorize("─" * 40, _Colors.DIM))
        self._write_line("Enter a follow-up question, or 'exit' to quit.")
        self.render_prompt("follow-up> ")

    def render_hitl_prompt(self, prompt: str, choices: list[str]) -> None:
        """Render a HITL prompt to the user."""
        self._write_line("")
        self._write_line(self._colorize("⚠ Input Required", _Colors.YELLOW + _Colors.BOLD))
        self._write_line(f"  {prompt}")
        self._write_line("")
        for choice in choices:
            self._write_line(f"  • {choice}")
        self._write_line("")
        self.render_prompt("choice> ")

    def render_error(self, what: str, cause: str, fix: str) -> None:
        """Render a structured error message (BR-017 format)."""
        self._write_line("")
        self._write_line(self._colorize(f"✗ {what}", _Colors.RED + _Colors.BOLD))
        self._write_line(self._colorize(f"  Cause: {cause}", _Colors.RED))
        self._write_line(self._colorize(f"  Fix:   {fix}", _Colors.YELLOW))
        self._write_line("")

    def render_report_path(self, file_path: str) -> None:
        """Render the report output path."""
        self._write_line("")
        self._write_line(self._colorize("✓ Report saved", _Colors.GREEN + _Colors.BOLD))
        self._write_line(f"  {file_path}")
        self._write_line("")

    def render_goodbye(self) -> None:
        """Render the exit message."""
        self._write_line("")
        self._write_line(self._colorize("Goodbye!", _Colors.DIM))

    # ── Private rendering methods ──────────────────────────────

    def _render_token_event(self, event: ResearchEvent) -> None:
        """Render token stream events (Channel 2)."""
        if event.event_type == EventType.TOKEN:
            text = event.payload.get("text", "")
            if not self._in_token_stream:
                self._write_line("")
                self._in_token_stream = True
            self._write(text)
            self._flush()
        elif event.event_type == EventType.TOKEN_STREAM_END:
            if self._in_token_stream:
                self._write("\n")
                self._in_token_stream = False

    def _render_state_event(self, event: ResearchEvent) -> None:
        """Render state transition events (Channel 1)."""
        # End any active token stream before printing state info
        if self._in_token_stream:
            self._write("\n")
            self._in_token_stream = False

        renderer = _STATE_RENDERERS.get(event.event_type)
        if renderer:
            line = renderer(event.payload, self._use_color)
            self._write_line(line)

    def _write(self, text: str) -> None:
        """Write text without newline."""
        self._output.write(text)

    def _write_line(self, text: str) -> None:
        """Write text with newline."""
        self._output.write(text + "\n")

    def _flush(self) -> None:
        """Flush output buffer."""
        self._output.flush()

    def _colorize(self, text: str, color: str) -> str:
        """Apply ANSI color if color is enabled."""
        if self._use_color:
            return f"{color}{text}{_Colors.RESET}"
        return text


# ── State event formatters ─────────────────────────────────────


def _fmt_plan_started(payload: dict, color: bool) -> str:
    subtopics = payload.get("subtopics", [])
    prefix = f"\033[36m▶\033[0m" if color else "▶"
    return f"{prefix} Planning: {len(subtopics)} subtopics identified"


def _fmt_search_executing(payload: dict, color: bool) -> str:
    subtopic = payload.get("subtopic", "")
    prefix = f"\033[2m  🔍\033[0m" if color else "  🔍"
    return f"{prefix} Searching: {subtopic}"


def _fmt_search_complete(payload: dict, color: bool) -> str:
    subtopic = payload.get("subtopic", "")
    count = payload.get("result_count", 0)
    prefix = f"\033[32m  ✓\033[0m" if color else "  ✓"
    return f"{prefix} Found {count} results for: {subtopic}"


def _fmt_extraction_started(payload: dict, color: bool) -> str:
    urls = payload.get("urls", [])
    prefix = f"\033[2m  📄\033[0m" if color else "  📄"
    return f"{prefix} Extracting content from {len(urls)} sources..."


def _fmt_extraction_complete(payload: dict, color: bool) -> str:
    url = payload.get("url", "")
    length = payload.get("content_length", 0)
    prefix = f"\033[32m  ✓\033[0m" if color else "  ✓"
    # Truncate URL for display
    display_url = url if len(url) <= 60 else url[:57] + "..."
    return f"{prefix} Extracted {length} chars from {display_url}"


def _fmt_synthesis_started(payload: dict, color: bool) -> str:
    iteration = payload.get("iteration", 0)
    prefix = f"\033[35m  🧠\033[0m" if color else "  🧠"
    return f"{prefix} Synthesizing findings (iteration {iteration})..."


def _fmt_synthesis_complete(payload: dict, color: bool) -> str:
    iteration = payload.get("iteration", 0)
    gaps = payload.get("gaps_found", 0)
    prefix = f"\033[32m  ✓\033[0m" if color else "  ✓"
    gap_info = f", {gaps} gaps identified" if gaps > 0 else ", no gaps"
    return f"{prefix} Synthesis complete (iteration {iteration}){gap_info}"


def _fmt_crawl_started(payload: dict, color: bool) -> str:
    domain = payload.get("domain", "")
    max_pages = payload.get("max_pages", 5)
    prefix = f"\033[2m  🕸\033[0m" if color else "  🕸"
    return f"{prefix} Crawling {domain} (up to {max_pages} pages)..."


def _fmt_crawl_complete(payload: dict, color: bool) -> str:
    domain = payload.get("domain", "")
    pages = payload.get("pages_crawled", 0)
    prefix = f"\033[32m  ✓\033[0m" if color else "  ✓"
    return f"{prefix} Crawled {pages} pages from {domain}"


def _fmt_follow_up_search(payload: dict, color: bool) -> str:
    query = payload.get("query", "")
    prefix = f"\033[36m  🔍\033[0m" if color else "  🔍"
    return f"{prefix} Follow-up search: {query}"


def _fmt_iteration_complete(payload: dict, color: bool) -> str:
    iteration = payload.get("iteration", 0)
    action = payload.get("next_action", "")
    prefix = f"\033[36m▶\033[0m" if color else "▶"
    return f"{prefix} Iteration {iteration} complete → {action}"


def _fmt_report_complete(payload: dict, color: bool) -> str:
    # Handled separately by render_report_path
    return ""


def _fmt_error(payload: dict, color: bool) -> str:
    what = payload.get("what", "Unknown error")
    cause = payload.get("cause", "")
    fix = payload.get("fix", "")
    if color:
        return (
            f"\033[31m✗ {what}\033[0m\n"
            f"\033[31m  Cause: {cause}\033[0m\n"
            f"\033[33m  Fix:   {fix}\033[0m"
        )
    return f"✗ {what}\n  Cause: {cause}\n  Fix:   {fix}"


def _fmt_timeout(payload: dict, color: bool) -> str:
    elapsed = payload.get("elapsed_ms", 0)
    elapsed_s = elapsed / 1000
    prefix = f"\033[33m⏱\033[0m" if color else "⏱"
    return f"{prefix} Time budget exceeded ({elapsed_s:.1f}s). Producing partial report..."


def _fmt_hitl_request(payload: dict, color: bool) -> str:
    # Handled separately by render_hitl_prompt
    return ""


# Map event types to their formatter functions
_STATE_RENDERERS: dict[EventType, callable] = {
    EventType.PLAN_STARTED: _fmt_plan_started,
    EventType.SEARCH_EXECUTING: _fmt_search_executing,
    EventType.SEARCH_COMPLETE: _fmt_search_complete,
    EventType.EXTRACTION_STARTED: _fmt_extraction_started,
    EventType.EXTRACTION_COMPLETE: _fmt_extraction_complete,
    EventType.SYNTHESIS_STARTED: _fmt_synthesis_started,
    EventType.SYNTHESIS_COMPLETE: _fmt_synthesis_complete,
    EventType.CRAWL_STARTED: _fmt_crawl_started,
    EventType.CRAWL_COMPLETE: _fmt_crawl_complete,
    EventType.FOLLOW_UP_SEARCH: _fmt_follow_up_search,
    EventType.ITERATION_COMPLETE: _fmt_iteration_complete,
    EventType.REPORT_COMPLETE: _fmt_report_complete,
    EventType.ERROR: _fmt_error,
    EventType.TIMEOUT: _fmt_timeout,
    EventType.HITL_REQUEST: _fmt_hitl_request,
}
