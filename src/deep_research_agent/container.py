"""Dependency injection container.

Wires all components together based on configuration. Provides both
production wiring (real adapters) and test wiring (in-memory doubles).
"""

from __future__ import annotations

from dataclasses import dataclass

from .cli.session import CLISessionController
from .config.provider import FileConfigProvider
from .domain.ports import (
    ConfigurationProvider,
    ReportGenerator,
    Synthesizer,
    WebResearchProvider,
)
from .orchestrator.engine import ResearchOrchestrator
from .orchestrator.event_bus import InProcessEventBus
from .report.in_memory import InMemoryReportGenerator
from .report.markdown_generator import MarkdownReportGenerator
from .synthesizer.in_memory import InMemorySynthesizer
from .web_research.in_memory import InMemoryWebResearch


@dataclass
class AppComponents:
    """All wired application components."""

    config_provider: ConfigurationProvider
    web_research: WebResearchProvider
    synthesizer: Synthesizer
    report_generator: ReportGenerator
    event_bus: InProcessEventBus
    orchestrator: ResearchOrchestrator
    cli_controller: CLISessionController


def create_production_container() -> AppComponents:
    """Create the production component graph.

    Wires real adapters for Tavily, Bedrock, and file-based reports.
    Configuration is resolved from environment and config files.
    """
    config_provider = FileConfigProvider()
    event_bus = InProcessEventBus()

    # Import real adapters
    from .web_research.tavily_adapter import TavilyAdapter
    from .synthesizer.bedrock_adapter import BedrockSynthesizer

    # Validate config to get settings
    validation = config_provider.validate_config()
    config = config_provider.get_config() if validation.is_valid else None

    output_dir = config.output_directory if config else "."

    web_research = TavilyAdapter()
    synthesizer = BedrockSynthesizer()
    report_generator = MarkdownReportGenerator(output_directory=output_dir)

    orchestrator = ResearchOrchestrator(
        web_research=web_research,
        synthesizer=synthesizer,
        report_generator=report_generator,
        config_provider=config_provider,
        event_bus=event_bus,
    )

    cli_controller = CLISessionController(
        orchestrator=orchestrator,
        config_provider=config_provider,
        event_bus=event_bus,
    )

    return AppComponents(
        config_provider=config_provider,
        web_research=web_research,
        synthesizer=synthesizer,
        report_generator=report_generator,
        event_bus=event_bus,
        orchestrator=orchestrator,
        cli_controller=cli_controller,
    )


def create_test_container(
    *,
    web_research: WebResearchProvider | None = None,
    synthesizer: Synthesizer | None = None,
    report_generator: ReportGenerator | None = None,
    config_provider: ConfigurationProvider | None = None,
    input_stream=None,
    output_stream=None,
) -> AppComponents:
    """Create a test container with in-memory doubles.

    All dependencies are injectable for testing purposes.
    """
    from .domain.entities import AppConfiguration, ConfigSource, ConfigValidationResult
    from .domain.exceptions import ConfigNotInitializedError

    class _TestConfigProvider(ConfigurationProvider):
        """In-memory config provider for integration tests."""

        def __init__(self) -> None:
            self._config = AppConfiguration(
                tavily_api_key_present=True,
                aws_credentials_resolved=True,
                default_model_id="test-model",
                output_directory="/tmp",
                max_iterations=3,
                config_source=ConfigSource.DEFAULTS_ONLY,
                model_context_window=200_000,
            )
            self._validated = False

        def get_config(self) -> AppConfiguration:
            if not self._validated:
                raise ConfigNotInitializedError("Not validated")
            return self._config

        def validate_config(self) -> ConfigValidationResult:
            self._validated = True
            return ConfigValidationResult(is_valid=True)

    cp = config_provider or _TestConfigProvider()
    wr = web_research or InMemoryWebResearch()
    synth = synthesizer or InMemorySynthesizer()
    rg = report_generator or InMemoryReportGenerator()
    event_bus = InProcessEventBus()

    orchestrator = ResearchOrchestrator(
        web_research=wr,
        synthesizer=synth,
        report_generator=rg,
        config_provider=cp,
        event_bus=event_bus,
    )

    cli_controller = CLISessionController(
        orchestrator=orchestrator,
        config_provider=cp,
        event_bus=event_bus,
        input_stream=input_stream,
        output_stream=output_stream,
    )

    return AppComponents(
        config_provider=cp,
        web_research=wr,
        synthesizer=synth,
        report_generator=rg,
        event_bus=event_bus,
        orchestrator=orchestrator,
        cli_controller=cli_controller,
    )
