"""Input validation and handling for the CLI (BR-003, BR-011).

Validates user input according to business rules before
passing to the orchestrator.
"""

from __future__ import annotations

from ..domain.entities import HITLChoice
from ..domain.exceptions import InvalidQueryError


# BR-003 constraints
MIN_QUERY_LENGTH = 2
EXIT_COMMANDS = {"exit", "quit", "q", ":q"}


class InputHandler:
    """Handles and validates user input for the CLI.

    Responsibilities:
    - Validate research queries (BR-003)
    - Detect exit commands
    - Validate HITL responses
    - Detect EOF (Ctrl+D)
    """

    def validate_query(self, raw_input: str) -> str:
        """Validate a research query (BR-003).

        Args:
            raw_input: Raw user input string.

        Returns:
            Cleaned, validated query string.

        Raises:
            InvalidQueryError: If the query fails validation.
        """
        cleaned = raw_input.strip()

        if not cleaned:
            raise InvalidQueryError(
                "Query cannot be empty",
            )

        if len(cleaned) < MIN_QUERY_LENGTH:
            raise InvalidQueryError(
                f"Query must be at least {MIN_QUERY_LENGTH} characters",
            )

        return cleaned

    def is_exit_command(self, raw_input: str) -> bool:
        """Check if the input is an exit command.

        Exit signals: 'exit', 'quit', 'q', ':q', or EOF (empty string from Ctrl+D).
        """
        stripped = raw_input.strip().lower()
        return stripped in EXIT_COMMANDS

    def validate_hitl_response(self, raw_input: str) -> HITLChoice:
        """Validate a HITL response from the user (BR-010).

        Accepts: 'continue', 'skip', 'abort' (case-insensitive).
        Also accepts abbreviated forms: 'c', 's', 'a'.

        Args:
            raw_input: Raw user input.

        Returns:
            Validated HITLChoice enum value.

        Raises:
            ValueError: If input is not a valid choice.
        """
        cleaned = raw_input.strip().lower()

        # Map abbreviated forms
        abbreviations = {
            "c": HITLChoice.CONTINUE,
            "s": HITLChoice.SKIP,
            "a": HITLChoice.ABORT,
            "continue": HITLChoice.CONTINUE,
            "skip": HITLChoice.SKIP,
            "abort": HITLChoice.ABORT,
        }

        if cleaned in abbreviations:
            return abbreviations[cleaned]

        valid_options = ["continue (c)", "skip (s)", "abort (a)"]
        raise ValueError(
            f"Invalid choice: '{raw_input.strip()}'. "
            f"Valid options: {', '.join(valid_options)}"
        )

    def parse_hitl_with_terms(
        self, raw_input: str
    ) -> tuple[HITLChoice, str | None]:
        """Parse HITL response that may include adjusted search terms.

        Format: 'continue: <adjusted terms>' or just 'continue'.

        Returns:
            Tuple of (choice, adjusted_terms_or_none).
        """
        cleaned = raw_input.strip()

        # Check for "continue: <terms>" format
        if ":" in cleaned:
            parts = cleaned.split(":", 1)
            choice_str = parts[0].strip()
            terms = parts[1].strip() if len(parts) > 1 else None

            try:
                choice = self.validate_hitl_response(choice_str)
                # Only 'continue' supports adjusted terms
                if choice == HITLChoice.CONTINUE and terms:
                    return choice, terms
                return choice, None
            except ValueError:
                raise

        # No colon — simple choice
        choice = self.validate_hitl_response(cleaned)
        return choice, None
