"""CLI state machine implementation (ENT-001).

Manages the CLISession lifecycle and enforces valid state transitions
as defined in the functional spec.
"""

from __future__ import annotations

from ..domain.entities import CLISession, CLIState


# Valid transitions: (current_state) -> [allowed_next_states]
_TRANSITIONS: dict[CLIState, list[CLIState]] = {
    CLIState.INITIALIZING: [CLIState.WAITING_FOR_QUERY, CLIState.EXIT],
    CLIState.WAITING_FOR_QUERY: [CLIState.RESEARCHING, CLIState.EXIT],
    CLIState.RESEARCHING: [CLIState.WAITING_FOR_INPUT, CLIState.REPORTING, CLIState.EXIT],
    CLIState.WAITING_FOR_INPUT: [CLIState.RESEARCHING, CLIState.REPORTING, CLIState.EXIT],
    CLIState.REPORTING: [CLIState.FOLLOW_UP, CLIState.EXIT],
    CLIState.FOLLOW_UP: [CLIState.RESEARCHING, CLIState.EXIT],
    CLIState.EXIT: [],
}


class InvalidTransitionError(Exception):
    """Raised when an invalid state transition is attempted."""

    def __init__(self, current: CLIState, target: CLIState) -> None:
        self.current = current
        self.target = target
        super().__init__(
            f"Invalid transition: {current.value} -> {target.value}"
        )


class CLIStateMachine:
    """Manages the CLISession state machine (ENT-001).

    Enforces valid transitions between CLI states as defined
    in the functional spec state machine table.
    """

    def __init__(self) -> None:
        self._session = CLISession()

    @property
    def session(self) -> CLISession:
        """Current CLI session."""
        return self._session

    @property
    def state(self) -> CLIState:
        """Current state."""
        return self._session.current_state

    @property
    def is_terminal(self) -> bool:
        """Whether the state machine is in a terminal state."""
        return self._session.current_state == CLIState.EXIT

    def can_transition(self, target: CLIState) -> bool:
        """Check if a transition to the target state is valid."""
        return target in _TRANSITIONS.get(self._session.current_state, [])

    def transition(self, target: CLIState) -> None:
        """Transition to a new state.

        Raises:
            InvalidTransitionError: If the transition is not valid.
        """
        if not self.can_transition(target):
            raise InvalidTransitionError(self._session.current_state, target)
        self._session.current_state = target

    # ── Convenience transition methods ─────────────────────────

    def config_valid(self) -> None:
        """Config validated successfully → WAITING_FOR_QUERY."""
        self.transition(CLIState.WAITING_FOR_QUERY)

    def config_invalid(self) -> None:
        """Config validation failed → EXIT."""
        self.transition(CLIState.EXIT)

    def query_submitted(self) -> None:
        """User submitted a research query → RESEARCHING."""
        self.transition(CLIState.RESEARCHING)

    def hitl_request(self) -> None:
        """HITL request received → WAITING_FOR_INPUT."""
        self.transition(CLIState.WAITING_FOR_INPUT)

    def hitl_response(self) -> None:
        """User responded to HITL → RESEARCHING."""
        self.transition(CLIState.RESEARCHING)

    def hitl_abort(self) -> None:
        """User aborted during HITL → REPORTING (partial)."""
        self.transition(CLIState.REPORTING)

    def report_complete(self) -> None:
        """Report generated → REPORTING."""
        self.transition(CLIState.REPORTING)

    def report_displayed(self) -> None:
        """Report path shown to user → FOLLOW_UP."""
        self.transition(CLIState.FOLLOW_UP)

    def follow_up_submitted(self) -> None:
        """User submitted follow-up → RESEARCHING."""
        self.transition(CLIState.RESEARCHING)

    def exit(self) -> None:
        """User requested exit → EXIT."""
        self.transition(CLIState.EXIT)
