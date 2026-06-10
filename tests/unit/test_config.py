"""Unit tests for Configuration component (CMP-006)."""

import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

from deep_research_agent.config.provider import FileConfigProvider
from deep_research_agent.domain.entities import ConfigSource
from deep_research_agent.domain.exceptions import ConfigNotInitializedError


class TestValidateConfig:
    """Tests for API-010: validate-config."""

    def test_valid_config_with_all_credentials(self, tmp_path):
        """BR-001: Application starts when all credentials are present."""
        env = {
            "TAVILY_API_KEY": "tvly-test-key-123",
            "AWS_ACCESS_KEY_ID": "AKIAIOSFODNN7EXAMPLE",
            "AWS_SECRET_ACCESS_KEY": "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
        }
        with patch.dict(os.environ, env, clear=False):
            provider = FileConfigProvider()
            result = provider.validate_config()

        assert result.is_valid is True
        assert result.missing_credentials == []
        assert result.error_messages == []

    def test_missing_tavily_key(self):
        """BR-001: Missing TAVILY_API_KEY prevents startup."""
        env = {
            "AWS_ACCESS_KEY_ID": "AKIAIOSFODNN7EXAMPLE",
            "AWS_SECRET_ACCESS_KEY": "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
        }
        with patch.dict(os.environ, env, clear=True):
            # Also need to mock away AWS credential files
            with patch("pathlib.Path.exists", return_value=False):
                provider = FileConfigProvider()
                result = provider.validate_config()

        assert result.is_valid is False
        assert "TAVILY_API_KEY" in result.missing_credentials

    def test_missing_aws_credentials(self, tmp_path):
        """BR-001: Missing AWS credentials prevents startup."""
        env = {"TAVILY_API_KEY": "tvly-test-key-123"}
        # Clear AWS env vars and mock away credential files
        with patch.dict(os.environ, env, clear=True):
            with patch("pathlib.Path.exists", return_value=False):
                provider = FileConfigProvider()
                result = provider.validate_config()

        assert result.is_valid is False
        assert "AWS_CREDENTIALS" in result.missing_credentials

    def test_empty_tavily_key_treated_as_missing(self):
        """BR-001: Empty/whitespace TAVILY_API_KEY is invalid."""
        env = {
            "TAVILY_API_KEY": "   ",
            "AWS_ACCESS_KEY_ID": "AKIAIOSFODNN7EXAMPLE",
            "AWS_SECRET_ACCESS_KEY": "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
        }
        with patch.dict(os.environ, env, clear=False):
            provider = FileConfigProvider()
            result = provider.validate_config()

        assert result.is_valid is False
        assert "TAVILY_API_KEY" in result.missing_credentials

    def test_error_messages_follow_three_part_format(self):
        """BR-017: All errors have what/cause/fix."""
        env = {}
        with patch.dict(os.environ, env, clear=True):
            with patch("pathlib.Path.exists", return_value=False):
                provider = FileConfigProvider()
                result = provider.validate_config()

        for msg in result.error_messages:
            assert msg.what, "Error message must have 'what'"
            assert msg.cause, "Error message must have 'cause'"
            assert msg.fix, "Error message must have 'fix'"

    def test_aws_credentials_from_profile(self):
        """AWS credentials detected via AWS_PROFILE env var."""
        env = {
            "TAVILY_API_KEY": "tvly-test-key-123",
            "AWS_PROFILE": "my-profile",
        }
        with patch.dict(os.environ, env, clear=True):
            provider = FileConfigProvider()
            result = provider.validate_config()

        assert result.is_valid is True
        config = provider.get_config()
        assert config.aws_credentials_resolved is True


class TestGetConfig:
    """Tests for API-009: get-config."""

    def test_get_config_before_validation_raises(self):
        """ConfigNotInitializedError if get_config called before validate_config."""
        provider = FileConfigProvider()
        with pytest.raises(ConfigNotInitializedError):
            provider.get_config()

    def test_get_config_returns_defaults(self):
        """Default configuration values when no config file exists."""
        env = {
            "TAVILY_API_KEY": "tvly-test-key-123",
            "AWS_ACCESS_KEY_ID": "AKIAIOSFODNN7EXAMPLE",
            "AWS_SECRET_ACCESS_KEY": "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
        }
        with patch.dict(os.environ, env, clear=False):
            provider = FileConfigProvider()
            provider.validate_config()
            config = provider.get_config()

        assert config.tavily_api_key_present is True
        assert config.aws_credentials_resolved is True
        assert config.default_model_id == "anthropic.claude-3-5-sonnet-20241022-v2:0"
        assert config.output_directory == "."
        assert config.max_iterations == 3
        assert config.model_context_window == 200_000

    def test_config_never_exposes_secrets(self):
        """BR-015: Configuration entity stores only presence booleans."""
        env = {
            "TAVILY_API_KEY": "tvly-super-secret-key",
            "AWS_ACCESS_KEY_ID": "AKIAIOSFODNN7EXAMPLE",
            "AWS_SECRET_ACCESS_KEY": "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
        }
        with patch.dict(os.environ, env, clear=False):
            provider = FileConfigProvider()
            provider.validate_config()
            config = provider.get_config()

        # The config should not contain actual secret values
        config_str = str(config)
        assert "tvly-super-secret-key" not in config_str
        assert "AKIAIOSFODNN7EXAMPLE" not in config_str
        assert "wJalrXUtnFEMI" not in config_str


class TestConfigFileLoading:
    """Tests for config file resolution."""

    def test_project_local_config_file(self, tmp_path, monkeypatch):
        """Config file in project directory takes precedence."""
        monkeypatch.chdir(tmp_path)
        config_file = tmp_path / "deep-research.yaml"
        config_file.write_text(
            "max_iterations: 2\noutput_directory: ./reports\n"
        )

        env = {
            "TAVILY_API_KEY": "tvly-test-key",
            "AWS_ACCESS_KEY_ID": "AKIAIOSFODNN7EXAMPLE",
            "AWS_SECRET_ACCESS_KEY": "secret",
        }
        with patch.dict(os.environ, env, clear=False):
            provider = FileConfigProvider()
            result = provider.validate_config()
            config = provider.get_config()

        assert result.is_valid is True
        assert config.max_iterations == 2
        assert config.output_directory == "./reports"
        assert config.config_source == ConfigSource.FILE_PROJECT

    def test_invalid_max_iterations_in_config(self, tmp_path, monkeypatch):
        """BR-002: Invalid max_iterations value detected."""
        monkeypatch.chdir(tmp_path)
        config_file = tmp_path / "deep-research.yaml"
        config_file.write_text("max_iterations: 10\n")

        env = {
            "TAVILY_API_KEY": "tvly-test-key",
            "AWS_ACCESS_KEY_ID": "AKIAIOSFODNN7EXAMPLE",
            "AWS_SECRET_ACCESS_KEY": "secret",
        }
        with patch.dict(os.environ, env, clear=False):
            provider = FileConfigProvider()
            result = provider.validate_config()

        assert result.is_valid is False
        assert len(result.invalid_fields) == 1
        assert result.invalid_fields[0].field_name == "max_iterations"

    def test_invalid_output_directory_in_config(self, tmp_path, monkeypatch):
        """BR-002: Empty output_directory is invalid."""
        monkeypatch.chdir(tmp_path)
        config_file = tmp_path / "deep-research.yaml"
        config_file.write_text("output_directory: ''\n")

        env = {
            "TAVILY_API_KEY": "tvly-test-key",
            "AWS_ACCESS_KEY_ID": "AKIAIOSFODNN7EXAMPLE",
            "AWS_SECRET_ACCESS_KEY": "secret",
        }
        with patch.dict(os.environ, env, clear=False):
            provider = FileConfigProvider()
            result = provider.validate_config()

        assert result.is_valid is False
        assert any(f.field_name == "output_directory" for f in result.invalid_fields)

    def test_defaults_only_when_no_config_file(self, tmp_path, monkeypatch):
        """ConfigSource.DEFAULTS_ONLY when no config file found."""
        monkeypatch.chdir(tmp_path)

        env = {
            "TAVILY_API_KEY": "tvly-test-key",
            "AWS_ACCESS_KEY_ID": "AKIAIOSFODNN7EXAMPLE",
            "AWS_SECRET_ACCESS_KEY": "secret",
        }
        with patch.dict(os.environ, env, clear=False):
            provider = FileConfigProvider()
            provider.validate_config()
            config = provider.get_config()

        assert config.config_source == ConfigSource.DEFAULTS_ONLY
        assert config.config_file_path is None
