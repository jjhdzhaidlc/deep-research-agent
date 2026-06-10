# Deep Research Agent

An AI-powered research assistant that autonomously investigates topics using iterative web search, content extraction, and LLM synthesis. Produces structured Markdown reports with source citations.

## Features

- **Iterative Research Loop**: Automatically decomposes queries into subtopics, searches, extracts, synthesizes, and identifies gaps for refinement
- **Streaming Output**: Real-time progress display with two-channel rendering (state events + LLM token stream)
- **Human-in-the-Loop**: Prompts for user input when search confidence is low
- **Follow-up Conversations**: Continue researching after the initial report
- **Structured Reports**: Markdown reports with executive summary, methodology, findings, takeaways, and source citations
- **Graceful Degradation**: Partial reports on timeout or API failures

## Prerequisites

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) (recommended) or pip
- Tavily API key ([get one here](https://tavily.com))
- AWS credentials with Amazon Bedrock model access (Claude 3.5 Sonnet)

## Installation

```bash
# Clone the repository
git clone <repository-url>
cd deep-research-agent

# Install with uv (recommended)
uv sync

# Or install with pip
pip install -e .
```

## Configuration

### Required Environment Variables

```bash
export TAVILY_API_KEY="tvly-your-api-key"
export AWS_ACCESS_KEY_ID="your-access-key"
export AWS_SECRET_ACCESS_KEY="your-secret-key"
export AWS_DEFAULT_REGION="us-east-1"  # or your preferred region
```

### Optional Configuration File

Create `~/.deep-research.yaml` or `./deep-research.yaml`:

```yaml
max_iterations: 3          # 1-3, number of refinement cycles
output_directory: ./reports # where to write report files
default_model_id: anthropic.claude-3-5-sonnet-20241022-v2:0
model_context_window: 200000
```

## Usage

```bash
# Run via module
uv run python -m deep_research_agent

# Or via installed script
uv run deep-research
```

### Interactive Session

```
Deep Research Agent v0.1.0
────────────────────────────────────────
Enter a research query to begin, or 'exit' to quit.

research> What are the latest advances in quantum computing?
▶ Planning: 3 subtopics identified
  🔍 Searching: quantum computing hardware advances 2024
  ✓ Found 10 results for: quantum computing hardware advances 2024
  📄 Extracting content from 3 sources...
  🧠 Synthesizing findings (iteration 0)...
  ✓ Synthesis complete (iteration 0), 2 gaps identified
▶ Iteration 0 complete → refine
...
✓ Report saved
  ./2024-01-15_quantum-computing-advances.md

────────────────────────────────────────
Enter a follow-up question, or 'exit' to quit.
follow-up> What about error correction specifically?
...
follow-up> exit

Goodbye!
```

### Exit Commands

- `exit`, `quit`, `q`, `:q` — clean session termination
- `Ctrl+D` (EOF) — same as exit
- `Ctrl+C` — interrupt and exit

### HITL Interaction

When search confidence is low, the agent pauses for guidance:

```
⚠ Input Required
  Low confidence for subtopic: quantum error correction. No search results found

  • continue (c) — retry with adjusted terms
  • skip (s) — skip this subtopic
  • abort (a) — generate partial report now

choice> continue: quantum error correction techniques 2024
```

## Architecture

```
src/deep_research_agent/
├── cli/                 # CMP-001: CLI Interface (state machine, renderer, input)
├── orchestrator/        # CMP-002: Research Orchestrator (engine, planner, event bus)
├── web_research/        # CMP-003: Web Research Provider (Tavily adapter)
├── synthesizer/         # CMP-004: Synthesizer (Bedrock adapter, token budget)
├── report/              # CMP-005: Report Generator (Markdown)
├── config/              # CMP-006: Configuration Provider
├── domain/              # Domain layer (entities, ports, exceptions, resilience)
├── container.py         # Dependency injection wiring
├── __main__.py          # Entry point
└── __init__.py
```

All external dependencies (Tavily, Bedrock) are behind abstract interfaces (ports), making them replaceable and testable with in-memory doubles.

## Development

```bash
# Run tests
uv run pytest

# Run tests with verbose output
uv run pytest -v

# Run only unit tests
uv run pytest tests/unit/

# Run only integration tests (uses in-memory doubles)
uv run pytest tests/integration/

# Skip tests that need real API credentials
uv run pytest -m "not integration"
```

## Business Rules

| Rule | Description |
|------|-------------|
| BR-003 | Queries ≥ 2 chars, not whitespace-only |
| BR-004 | Max 3 refinement iterations |
| BR-005 | 5-minute time budget (partial report on timeout) |
| BR-006 | Prompt size ≤ 80% of model context window |
| BR-008 | Extract top-3 URLs by relevance per subtopic |
| BR-010 | HITL triggered on zero results or low confidence |
| BR-012 | Tavily: 2 retries with exponential backoff |
| BR-013 | Bedrock: 2 retries with actionable guidance |
| BR-017 | Errors follow three-part format (what/cause/fix) |
| BR-020 | Report filenames: timestamp + slug, unique |

## License

MIT
