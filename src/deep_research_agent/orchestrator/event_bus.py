"""Event bus for research progress events (API-008).

Provides a simple in-process pub/sub mechanism for streaming events
from the orchestrator to the CLI.
"""

from __future__ import annotations

from typing import Callable

from ..domain.entities import EventChannel, EventType, ResearchEvent, _now
from ..domain.ports import EventEmitter


class InProcessEventBus(EventEmitter):
    """In-process event emitter for the research orchestrator.

    Subscribers receive events synchronously. Used within a single process
    to relay events from the orchestrator to the CLI rendering layer.
    """

    def __init__(self) -> None:
        self._listeners: list[Callable[[ResearchEvent], None]] = []

    def subscribe(self, listener: Callable[[ResearchEvent], None]) -> None:
        """Register an event listener."""
        self._listeners.append(listener)

    def unsubscribe(self, listener: Callable[[ResearchEvent], None]) -> None:
        """Remove an event listener."""
        self._listeners = [l for l in self._listeners if l is not listener]

    def emit(self, event: ResearchEvent) -> None:
        """Emit an event to all registered listeners."""
        for listener in self._listeners:
            listener(event)

    # ── Convenience emitters for typed events ──────────────────

    def emit_plan_started(self, subtopics: list[str]) -> None:
        """Emit PLAN_STARTED event."""
        self.emit(ResearchEvent(
            channel=EventChannel.STATE,
            event_type=EventType.PLAN_STARTED,
            payload={"subtopics": subtopics},
            timestamp=_now(),
        ))

    def emit_search_executing(self, subtopic: str, query: str) -> None:
        """Emit SEARCH_EXECUTING event."""
        self.emit(ResearchEvent(
            channel=EventChannel.STATE,
            event_type=EventType.SEARCH_EXECUTING,
            payload={"subtopic": subtopic, "query": query},
            timestamp=_now(),
        ))

    def emit_search_complete(self, subtopic: str, result_count: int) -> None:
        """Emit SEARCH_COMPLETE event."""
        self.emit(ResearchEvent(
            channel=EventChannel.STATE,
            event_type=EventType.SEARCH_COMPLETE,
            payload={"subtopic": subtopic, "result_count": result_count},
            timestamp=_now(),
        ))

    def emit_extraction_started(self, urls: list[str]) -> None:
        """Emit EXTRACTION_STARTED event."""
        self.emit(ResearchEvent(
            channel=EventChannel.STATE,
            event_type=EventType.EXTRACTION_STARTED,
            payload={"urls": urls},
            timestamp=_now(),
        ))

    def emit_extraction_complete(self, url: str, content_length: int) -> None:
        """Emit EXTRACTION_COMPLETE event."""
        self.emit(ResearchEvent(
            channel=EventChannel.STATE,
            event_type=EventType.EXTRACTION_COMPLETE,
            payload={"url": url, "content_length": content_length},
            timestamp=_now(),
        ))

    def emit_synthesis_started(self, iteration: int) -> None:
        """Emit SYNTHESIS_STARTED event."""
        self.emit(ResearchEvent(
            channel=EventChannel.STATE,
            event_type=EventType.SYNTHESIS_STARTED,
            payload={"iteration": iteration},
            timestamp=_now(),
        ))

    def emit_synthesis_complete(self, iteration: int, gaps_found: int) -> None:
        """Emit SYNTHESIS_COMPLETE event."""
        self.emit(ResearchEvent(
            channel=EventChannel.STATE,
            event_type=EventType.SYNTHESIS_COMPLETE,
            payload={"iteration": iteration, "gaps_found": gaps_found},
            timestamp=_now(),
        ))

    def emit_iteration_complete(self, iteration: int, next_action: str) -> None:
        """Emit ITERATION_COMPLETE event."""
        self.emit(ResearchEvent(
            channel=EventChannel.STATE,
            event_type=EventType.ITERATION_COMPLETE,
            payload={"iteration": iteration, "next_action": next_action},
            timestamp=_now(),
        ))

    def emit_report_complete(self, file_path: str) -> None:
        """Emit REPORT_COMPLETE event."""
        self.emit(ResearchEvent(
            channel=EventChannel.STATE,
            event_type=EventType.REPORT_COMPLETE,
            payload={"file_path": file_path},
            timestamp=_now(),
        ))

    def emit_error(self, what: str, cause: str, fix: str) -> None:
        """Emit ERROR event."""
        self.emit(ResearchEvent(
            channel=EventChannel.STATE,
            event_type=EventType.ERROR,
            payload={"what": what, "cause": cause, "fix": fix},
            timestamp=_now(),
        ))

    def emit_timeout(self, elapsed_ms: int, partial_report_path: str) -> None:
        """Emit TIMEOUT event."""
        self.emit(ResearchEvent(
            channel=EventChannel.STATE,
            event_type=EventType.TIMEOUT,
            payload={"elapsed_ms": elapsed_ms, "partial_report_path": partial_report_path},
            timestamp=_now(),
        ))

    def emit_hitl_request(self, prompt: str, choices: list[str]) -> None:
        """Emit HITL_REQUEST event."""
        self.emit(ResearchEvent(
            channel=EventChannel.STATE,
            event_type=EventType.HITL_REQUEST,
            payload={"prompt": prompt, "choices": choices},
            timestamp=_now(),
        ))

    def emit_token(self, text: str) -> None:
        """Emit TOKEN event (channel 2)."""
        self.emit(ResearchEvent(
            channel=EventChannel.TOKEN,
            event_type=EventType.TOKEN,
            payload={"text": text},
            timestamp=_now(),
        ))

    def emit_token_stream_end(self) -> None:
        """Emit TOKEN_STREAM_END event (channel 2)."""
        self.emit(ResearchEvent(
            channel=EventChannel.TOKEN,
            event_type=EventType.TOKEN_STREAM_END,
            payload={},
            timestamp=_now(),
        ))

    def emit_follow_up_search(self, query: str, reason: str) -> None:
        """Emit FOLLOW_UP_SEARCH event."""
        self.emit(ResearchEvent(
            channel=EventChannel.STATE,
            event_type=EventType.FOLLOW_UP_SEARCH,
            payload={"query": query, "reason": reason},
            timestamp=_now(),
        ))

    def emit_crawl_started(self, domain: str, max_pages: int) -> None:
        """Emit CRAWL_STARTED event."""
        self.emit(ResearchEvent(
            channel=EventChannel.STATE,
            event_type=EventType.CRAWL_STARTED,
            payload={"domain": domain, "max_pages": max_pages},
            timestamp=_now(),
        ))

    def emit_crawl_complete(self, domain: str, pages_crawled: int) -> None:
        """Emit CRAWL_COMPLETE event."""
        self.emit(ResearchEvent(
            channel=EventChannel.STATE,
            event_type=EventType.CRAWL_COMPLETE,
            payload={"domain": domain, "pages_crawled": pages_crawled},
            timestamp=_now(),
        ))
