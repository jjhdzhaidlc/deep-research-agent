"""Configuration provider implementation (CMP-006).

Resolves runtime configuration from environment variables, config files,
and defaults. Implements API-009 (get-config) and API-010 (validate-config).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

import yaml

from ..domain.entities import (
    AppConfiguration,
    ConfigSource,
    ConfigValidationResult,
    ErrorMessage,
    InvalidField,
)
from ..domain.exceptions import ConfigNotInitializedError
from ..domain.ports import ConfigurationProvider


class FileConfigProvider(ConfigurationProvider):
    """Production configuration provider.

    Resolution order:
    1. Environment variables (credentials only)
    2. Config file (./deep-research.yaml or ~/.deep-research.yaml)
    3. Built-in defaults
    """

    def __init__(self) -> None:
        self._config: Optional[AppConfiguration] = None
        self._validated: bool = False

    def get_config(self) -> AppConfiguration:
        """Return the resolved configuration (API-009).

        BR-015: Never exposes secret values — only presence booleans.
        """
        if not self._validated or self._config is None:
            raise ConfigNotInitializedError(
                "Configuration not initialized. Call validate_config() first."
            )
        return self._config

    def validate_config(self) -> ConfigValidationResult:
        """Perform startup configuration validation (API-010).

        BR-001: Credentials must be present.
        BR-002: Config file values must be valid.
        """
        missing_credentials: list[str] = []
        invalid_fields: list[InvalidField] = []
        error_messages: list[ErrorMessage] = []

        # Check TAVILY_API_KEY
        tavily_key = os.environ.get("TAVILY_API_KEY", "").strip()
        tavily_present = bool(tavily_key)
        if not tavily_present:
            missing_credentials.append("TAVILY_API_KEY")
            error_messages.append(
                ErrorMessage(
                    what="Missing Tavily API key",
                    cause="TAVILY_API_KEY environment variable is not set or empty",
                    fix="Export TAVILY_API_KEY=<your-key> in your shell configuration",
                )
            )

        # Check AWS credentials
        aws_resolved = self._check_aws_credentials()
        if not aws_resolved:
            missing_credentials.append("AWS_CREDENTIALS")
            error_messages.append(
                ErrorMessage(
                    what="AWS credentials not found",
                    cause="No AWS credentials could be resolved via environment variables, credential files, or IAM roles",
                    fix="Configure AWS credentials: set AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY, or configure ~/.aws/credentials",
                )
            )

        # Load config file
        config_source, config_file_path, file_values = self._load_config_file()

        # Validate config file values (BR-002)
        validated_values = self._validate_file_values(
            file_values, invalid_fields, error_messages
        )

        # Build the configuration
        is_valid = len(missing_credentials) == 0 and len(invalid_fields) == 0

        self._config = AppConfiguration(
            tavily_api_key_present=tavily_present,
            aws_credentials_resolved=aws_resolved,
            default_model_id=validated_values.get(
                "default_model_id", "anthropic.claude-3-5-sonnet-20241022-v2:0"
            ),
            output_directory=validated_values.get("output_directory", "."),
            max_iterations=validated_values.get("max_iterations", 3),
            config_file_path=config_file_path,
            config_source=config_source,
            model_context_window=validated_values.get("model_context_window", 200_000),
        )
        self._validated = True

        return ConfigValidationResult(
            is_valid=is_valid,
            missing_credentials=missing_credentials,
            invalid_fields=invalid_fields,
            error_messages=error_messages,
        )

    def _check_aws_credentials(self) -> bool:
        """Check if AWS credentials are resolvable.

        Checks environment variables first, then credential files.
        """
        # Check env vars
        if os.environ.get("AWS_ACCESS_KEY_ID") and os.environ.get("AWS_SECRET_ACCESS_KEY"):
            return True

        # Check AWS credential file
        aws_creds_file = Path.home() / ".aws" / "credentials"
        if aws_creds_file.exists():
            return True

        # Check AWS config file (for SSO/role-based)
        aws_config_file = Path.home() / ".aws" / "config"
        if aws_config_file.exists():
            return True

        # Check if running with IAM role (e.g., EC2, ECS) - trust boto3 to handle
        if os.environ.get("AWS_PROFILE"):
            return True

        return False

    def _load_config_file(self) -> tuple[ConfigSource, Optional[str], dict[str, Any]]:
        """Load configuration from YAML file.

        Resolution order:
        1. ./deep-research.yaml (project-local)
        2. ~/.deep-research.yaml (user home)
        """
        # Project-local
        project_path = Path("./deep-research.yaml")
        if project_path.exists():
            values = self._read_yaml(project_path)
            return ConfigSource.FILE_PROJECT, str(project_path.resolve()), values

        # User home
        home_path = Path.home() / ".deep-research.yaml"
        if home_path.exists():
            values = self._read_yaml(home_path)
            return ConfigSource.FILE_HOME, str(home_path), values

        return ConfigSource.DEFAULTS_ONLY, None, {}

    def _read_yaml(self, path: Path) -> dict[str, Any]:
        """Read and parse a YAML config file."""
        try:
            with open(path) as f:
                data = yaml.safe_load(f)
            return data if isinstance(data, dict) else {}
        except (yaml.YAMLError, OSError):
            return {}

    def _validate_file_values(
        self,
        values: dict[str, Any],
        invalid_fields: list[InvalidField],
        error_messages: list[ErrorMessage],
    ) -> dict[str, Any]:
        """Validate config file values and return validated dict (BR-002)."""
        validated: dict[str, Any] = {}

        if not values:
            return validated

        # Validate max_iterations
        if "max_iterations" in values:
            val = values["max_iterations"]
            if not isinstance(val, int) or val < 1 or val > 3:
                invalid_fields.append(
                    InvalidField(
                        field_name="max_iterations",
                        provided_value_type=type(val).__name__,
                        expected_format="integer between 1 and 3",
                        error_message=f"max_iterations must be 1-3, got: {val}",
                    )
                )
                error_messages.append(
                    ErrorMessage(
                        what=f"Invalid configuration value for max_iterations: {val}",
                        cause="max_iterations must be an integer between 1 and 3",
                        fix="Set max_iterations to 1, 2, or 3 in your config file",
                    )
                )
            else:
                validated["max_iterations"] = val

        # Validate output_directory
        if "output_directory" in values:
            val = values["output_directory"]
            if not isinstance(val, str) or not val.strip():
                invalid_fields.append(
                    InvalidField(
                        field_name="output_directory",
                        provided_value_type=type(val).__name__,
                        expected_format="non-empty string path",
                        error_message=f"output_directory must be a non-empty string",
                    )
                )
                error_messages.append(
                    ErrorMessage(
                        what="Invalid output_directory value",
                        cause="output_directory must be a non-empty string path",
                        fix="Set output_directory to a valid directory path",
                    )
                )
            else:
                validated["output_directory"] = val.strip()

        # Validate default_model_id
        if "default_model_id" in values:
            val = values["default_model_id"]
            if not isinstance(val, str) or not val.strip():
                invalid_fields.append(
                    InvalidField(
                        field_name="default_model_id",
                        provided_value_type=type(val).__name__,
                        expected_format="non-empty string (Bedrock model ID)",
                        error_message="default_model_id must be a non-empty string",
                    )
                )
                error_messages.append(
                    ErrorMessage(
                        what="Invalid default_model_id value",
                        cause="default_model_id must be a valid Bedrock model identifier",
                        fix="Set default_model_id to a valid model ID like 'anthropic.claude-3-5-sonnet-20241022-v2:0'",
                    )
                )
            else:
                validated["default_model_id"] = val.strip()

        # Validate model_context_window
        if "model_context_window" in values:
            val = values["model_context_window"]
            if not isinstance(val, int) or val < 1024:
                invalid_fields.append(
                    InvalidField(
                        field_name="model_context_window",
                        provided_value_type=type(val).__name__,
                        expected_format="integer >= 1024",
                        error_message=f"model_context_window must be >= 1024, got: {val}",
                    )
                )
                error_messages.append(
                    ErrorMessage(
                        what=f"Invalid model_context_window: {val}",
                        cause="model_context_window must be at least 1024 tokens",
                        fix="Set model_context_window to a reasonable value (e.g., 200000)",
                    )
                )
            else:
                validated["model_context_window"] = val

        return validated
