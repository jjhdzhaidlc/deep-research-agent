"""Research Orchestrator component (CMP-002).

Central coordination engine that owns the full research lifecycle:
- Decomposes queries into subtopics (planning)
- Executes iterative search-extract-synthesize loop
- Performs gap analysis between iterations
- Manages context window budget
- Holds session state for follow-ups
- Coordinates human-in-the-loop interactions
"""

from .engine import ResearchOrchestrator

__all__ = ["ResearchOrchestrator"]
