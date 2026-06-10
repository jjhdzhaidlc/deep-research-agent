"""Entry point for the deep-research-agent CLI.

Usage:
    python -m deep_research_agent
    deep-research  (if installed via pip/uv)
"""

from __future__ import annotations

import asyncio
import sys


def main() -> None:
    """Main entry point for the deep-research-agent.

    Creates the production component graph and runs the CLI session.
    Exit code:
    - 0: Normal exit (user typed 'exit' or session completed)
    - 1: Configuration validation failed
    - 2: Unexpected error
    """
    try:
        exit_code = asyncio.run(_async_main())
    except KeyboardInterrupt:
        # Clean exit on Ctrl+C
        print("\nInterrupted. Goodbye!")
        exit_code = 0
    except Exception as e:
        # Catch-all: never crash with unhandled exception (per WF-005)
        print(f"\nUnexpected error: {e}", file=sys.stderr)
        exit_code = 2

    sys.exit(exit_code)


async def _async_main() -> int:
    """Async main — creates container and runs the CLI session."""
    from .container import create_production_container

    components = create_production_container()
    return await components.cli_controller.run()


if __name__ == "__main__":
    main()
