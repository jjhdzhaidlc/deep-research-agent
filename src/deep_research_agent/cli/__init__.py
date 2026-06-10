"""CLI Interface component (CMP-001).

Provides the terminal-based user interface for the deep research agent.
Implements the CLISession state machine (ENT-001), input validation,
streaming output rendering, HITL interaction, and error formatting.
"""

from .state_machine import CLIStateMachine, InvalidTransitionError
from .renderer import StreamingRenderer
from .input_handler import InputHandler
from .error_formatter import format_error, format_validation_errors
from .session import CLISessionController

__all__ = [
    "CLIStateMachine",
    "InvalidTransitionError",
    "StreamingRenderer",
    "InputHandler",
    "CLISessionController",
    "format_error",
    "format_validation_errors",
]
