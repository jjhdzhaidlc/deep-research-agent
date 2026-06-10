# Implementation Map

> Traceability from design artifacts to implementation files.
> Maps every component, entity, API, and business rule to source and test locations.

## Components

| Component ID | Name | Source Files | Test Files |
|---|---|---|---|
| CMP-001 | CLI Interface | `src/deep_research_agent/cli/state_machine.py`, `cli/renderer.py`, `cli/input_handler.py`, `cli/error_formatter.py`, `cli/session.py` | `tests/unit/test_cli.py` |
| CMP-002 | Research Orchestrator | `src/deep_research_agent/orchestrator/engine.py`, `orchestrator/planner.py`, `orchestrator/event_bus.py` | `tests/unit/test_orchestrator.py` |
| CMP-003 | Web Research Provider | `src/deep_research_agent/web_research/tavily_adapter.py`, `web_research/in_memory.py` | `tests/unit/test_web_research.py` |
| CMP-004 | Synthesizer | `src/deep_research_agent/synthesizer/bedrock_adapter.py`, `synthesizer/in_memory.py`, `synthesizer/token_budget.py` | `tests/unit/test_synthesizer.py` |
| CMP-005 | Report Generator | `src/deep_research_agent/report/markdown_generator.py`, `report/in_memory.py` | `tests/unit/test_report.py` |
| CMP-006 | Configuration | `src/deep_research_agent/config/provider.py` | `tests/unit/test_config.py` |

## Entities

| Entity ID | Name | Source File | Line Range |
|---|---|---|---|
| ENT-001 | CLISession | `src/deep_research_agent/domain/entities.py` | CLISession dataclass |
| ENT-002 | ResearchSession | `src/deep_research_agent/domain/entities.py` | ResearchSession dataclass |
| ENT-003 | ResearchPlan | `src/deep_research_agent/domain/entities.py` | ResearchPlan dataclass |
| ENT-004 | ResearchIteration | `src/deep_research_agent/domain/entities.py` | ResearchIteration dataclass |
| ENT-005 | SessionContext | `src/deep_research_agent/domain/entities.py` | SessionContext dataclass |
| ENT-006 | SearchResult | `src/deep_research_agent/domain/entities.py` | SearchResult dataclass |
| ENT-007 | ExtractedContent | `src/deep_research_agent/domain/entities.py` | ExtractedContent dataclass |
| ENT-008 | WebResearchRequest | `src/deep_research_agent/domain/entities.py` | WebResearchRequest dataclass |
| ENT-009 | SynthesisRequest | `src/deep_research_agent/domain/entities.py` | SynthesisRequest dataclass |
| ENT-010 | SynthesisResult | `src/deep_research_agent/domain/entities.py` | SynthesisResult dataclass |
| ENT-011 | ResearchReport | `src/deep_research_agent/domain/entities.py` | ResearchReport dataclass |
| ENT-012 | ReportMetadata | `src/deep_research_agent/domain/entities.py` | ReportMetadata dataclass |
| ENT-013 | AppConfiguration | `src/deep_research_agent/domain/entities.py` | AppConfiguration dataclass |
| ENT-014 | ConfigValidationResult | `src/deep_research_agent/domain/entities.py` | ConfigValidationResult dataclass |

## APIs (Internal Interfaces)

| API ID | Name | Provider | Source File | Test Coverage |
|---|---|---|---|---|
| API-001 | submit-query | CMP-002 | `orchestrator/engine.py::submit_query` | `test_orchestrator.py::TestHappyPath` |
| API-002 | submit-follow-up | CMP-002 | `orchestrator/engine.py::submit_follow_up` | `test_orchestrator.py::TestFollowUp` |
| API-003 | web-search | CMP-003 | `web_research/tavily_adapter.py::search` | `test_web_research.py` |
| API-004 | web-extract | CMP-003 | `web_research/tavily_adapter.py::extract` | `test_web_research.py` |
| API-005 | web-crawl | CMP-003 | `web_research/tavily_adapter.py::crawl` | `test_web_research.py` |
| API-006 | synthesize | CMP-004 | `synthesizer/bedrock_adapter.py::synthesize` | `test_synthesizer.py` |
| API-007 | generate-report | CMP-005 | `report/markdown_generator.py::generate` | `test_report.py` |
| API-008 | research-events | CMP-002 | `orchestrator/event_bus.py` | `test_orchestrator.py::TestEventBus` |
| API-009 | get-config | CMP-006 | `config/provider.py::get_config` | `test_config.py` |
| API-010 | validate-config | CMP-006 | `config/provider.py::validate_config` | `test_config.py` |
| API-011 | submit-hitl-response | CMP-002 | `orchestrator/engine.py::submit_hitl_response` | `test_orchestrator.py` |

## Business Rules

| Rule ID | Description | Enforced In | Tested In |
|---|---|---|---|
| BR-001 | Required credentials at startup | `config/provider.py` | `test_config.py` |
| BR-002 | Config file values valid | `config/provider.py` | `test_config.py` |
| BR-003 | Query ≥ 2 chars, not whitespace | `cli/input_handler.py` | `test_cli.py::TestInputHandler` |
| BR-004 | Max 3 iterations | `orchestrator/engine.py` | `test_orchestrator.py::TestIterativeRefinement` |
| BR-005 | 5-minute time budget | `orchestrator/engine.py` | `test_orchestrator.py` (via mock time) |
| BR-006 | 80% context window budget | `synthesizer/token_budget.py`, `orchestrator/engine.py` | `test_synthesizer.py` |
| BR-007 | Compress between iterations | `orchestrator/engine.py` | `test_orchestrator.py::TestHappyPath` |
| BR-008 | Top-3 URLs by relevance | `orchestrator/engine.py` | `test_orchestrator.py::TestTop3Selection` |
| BR-009 | Max 5 crawl pages | `web_research/tavily_adapter.py` | `test_web_research.py` |
| BR-010 | HITL on low confidence | `orchestrator/engine.py` | `test_orchestrator.py` |
| BR-011 | Streaming stops during HITL | `cli/renderer.py` | `test_cli.py::TestStreamingRenderer` |
| BR-012 | Tavily 2 retries + backoff | `domain/resilience.py`, `web_research/tavily_adapter.py` | `test_resilience.py`, `test_web_research.py` |
| BR-013 | Bedrock 2 retries + guidance | `domain/resilience.py`, `synthesizer/bedrock_adapter.py` | `test_resilience.py`, `test_synthesizer.py` |
| BR-014 | 3+ failures → partial report | `orchestrator/engine.py` | `test_orchestrator.py::TestErrorHandling` |
| BR-015 | Never expose secrets | `config/provider.py` | `test_config.py` |
| BR-016 | First output within 5s | `cli/renderer.py`, `orchestrator/engine.py` | Integration tests |
| BR-017 | Error format: what/cause/fix | `cli/error_formatter.py` | `test_cli.py::TestErrorFormatting` |
| BR-018 | Follow-ups use existing context | `orchestrator/engine.py` | `test_orchestrator.py::TestFollowUp` |
| BR-019 | No persistence across sessions | `orchestrator/engine.py` (in-memory only) | Design constraint |
| BR-020 | Unique filenames | `report/markdown_generator.py` | `test_report.py::TestFilenameGeneration` |
| BR-021 | 5 substantive report sections | `report/markdown_generator.py` | `test_report.py::TestReportGeneration` |
| BR-022 | Providers replaceable | Port/adapter architecture | All tests use in-memory doubles |
| BR-023 | Max 8 subtopics per plan | `orchestrator/planner.py` | `test_orchestrator.py::TestPlanner` |

## State Machines

| State Machine | Entity | Source File | Test Coverage |
|---|---|---|---|
| CLI State Machine | ENT-001 | `cli/state_machine.py` | `test_cli.py::TestCLIStateMachine` |
| Research Session | ENT-002 | `orchestrator/engine.py` | `test_orchestrator.py` |
| Research Iteration | ENT-004 | `orchestrator/engine.py` | `test_orchestrator.py` |

## Workflows

| Workflow | Description | Implementation | Test Coverage |
|---|---|---|---|
| WF-001 | Startup & Initialization | `cli/session.py::run`, `config/provider.py` | `test_full_flow.py::TestConfigFailure` |
| WF-002 | Core Research Cycle | `orchestrator/engine.py::_run_research_loop` | `test_orchestrator.py::TestHappyPath`, `test_full_flow.py::TestHappyPathFlow` |
| WF-003 | Iterative Refinement | `orchestrator/engine.py::_run_research_loop` | `test_orchestrator.py::TestIterativeRefinement` |
| WF-004 | HITL Interruption | `orchestrator/engine.py::_handle_hitl`, `cli/session.py` | `test_orchestrator.py`, `test_cli.py` |
| WF-005 | Error & Degradation | `orchestrator/engine.py`, `domain/resilience.py` | `test_orchestrator.py::TestErrorHandling` |
| WF-006 | Follow-up Interaction | `orchestrator/engine.py::submit_follow_up` | `test_orchestrator.py::TestFollowUp`, `test_full_flow.py` |
| WF-007 | Timeout Handling | `orchestrator/engine.py::_handle_timeout` | `test_orchestrator.py` |

## Integration & Entry Point

| Artifact | Source File | Purpose |
|---|---|---|
| DI Container | `src/deep_research_agent/container.py` | Wires all components together |
| Entry Point | `src/deep_research_agent/__main__.py` | CLI entry point (asyncio bootstrap) |
| Integration Tests | `tests/integration/test_full_flow.py` | End-to-end tests with in-memory doubles |

## Test Summary

| Test File | Count | Scope |
|---|---|---|
| `tests/unit/test_entities.py` | Entity creation & validation | Unit |
| `tests/unit/test_config.py` | Configuration validation | Unit |
| `tests/unit/test_web_research.py` | Web research interface & retry | Unit |
| `tests/unit/test_synthesizer.py` | Synthesis & token budget | Unit |
| `tests/unit/test_report.py` | Report generation & filenames | Unit |
| `tests/unit/test_orchestrator.py` | Orchestrator state machine & loop | Unit |
| `tests/unit/test_resilience.py` | Retry logic | Unit |
| `tests/unit/test_cli.py` | CLI state machine, input, renderer | Unit |
| `tests/integration/test_full_flow.py` | Full flow with in-memory doubles | Integration |

**Total tests: 177** (all passing)
