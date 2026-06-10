"""Unit tests for Report Generator component (CMP-005)."""

import pytest
from pathlib import Path

from deep_research_agent.domain.ports import GenerateReportPayload
from deep_research_agent.report.markdown_generator import MarkdownReportGenerator


class TestFilenameGeneration:
    """Tests for BR-020: Unique filename generation."""

    def test_slug_from_simple_query(self):
        gen = MarkdownReportGenerator()
        slug = gen._generate_slug("What is machine learning?")
        assert slug == "what-is-machine-learning"

    def test_slug_truncates_at_50_chars(self):
        gen = MarkdownReportGenerator()
        long_query = "A" * 100
        slug = gen._generate_slug(long_query)
        # After lowercasing and truncating to 50 chars
        assert len(slug) <= 50

    def test_slug_removes_special_characters(self):
        gen = MarkdownReportGenerator()
        slug = gen._generate_slug("What's the impact of AI & ML on healthcare?")
        assert "'" not in slug
        assert "&" not in slug
        assert all(c.isalnum() or c == "-" for c in slug)

    def test_slug_empty_query_defaults(self):
        gen = MarkdownReportGenerator()
        slug = gen._generate_slug("")
        assert slug == "research"

    def test_filename_format(self):
        gen = MarkdownReportGenerator()
        filename = gen._generate_filename("test-query")
        # Format: YYYY-MM-DD_<slug>.md
        assert filename.endswith("_test-query.md")
        # Date part
        date_part = filename.split("_")[0]
        assert len(date_part) == 10  # YYYY-MM-DD

    def test_collision_resolution(self, tmp_path):
        """BR-020: Numeric suffix added for collisions."""
        gen = MarkdownReportGenerator(output_directory=str(tmp_path))

        # Create a conflicting file
        existing = tmp_path / "2024-01-01_test.md"
        existing.write_text("existing")

        resolved = gen._resolve_collision(existing)
        assert resolved.name == "2024-01-01_test-1.md"

    def test_collision_resolution_multiple(self, tmp_path):
        """Multiple collisions increment the counter."""
        gen = MarkdownReportGenerator(output_directory=str(tmp_path))

        # Create multiple conflicting files
        (tmp_path / "2024-01-01_test.md").write_text("v1")
        (tmp_path / "2024-01-01_test-1.md").write_text("v2")
        (tmp_path / "2024-01-01_test-2.md").write_text("v3")

        original = tmp_path / "2024-01-01_test.md"
        resolved = gen._resolve_collision(original)
        assert resolved.name == "2024-01-01_test-3.md"


class TestReportGeneration:
    """Tests for report generation (API-007)."""

    @pytest.mark.asyncio
    async def test_generates_valid_report(self, tmp_path):
        """Full report generation with all 5 sections."""
        gen = MarkdownReportGenerator(output_directory=str(tmp_path))
        payload = GenerateReportPayload(
            session_id="test-session-id",
            original_query="What is deep learning?",
            findings="Deep learning is a subset of machine learning. It uses neural networks with multiple layers to learn representations.",
            sources=[
                {"url": "https://example.com/dl", "title": "DL Guide", "relevance_context": "Comprehensive overview"},
            ],
            subtopics=["Neural Networks", "Applications"],
            remaining_gaps=[],
            is_partial=False,
            methodology_context={
                "iterations_completed": 2,
                "total_sources_consulted": 5,
                "tools_used": ["Tavily Search", "Tavily Extract"],
                "elapsed_time_ms": 45000,
            },
        )

        metadata = await gen.generate(payload)

        # Verify metadata
        assert metadata.filename.endswith(".md")
        assert metadata.file_size_bytes > 0
        assert Path(metadata.file_path).exists()

        # Verify content has all 5 sections
        content = Path(metadata.file_path).read_text()
        assert "## Executive Summary" in content
        assert "## Methodology" in content
        assert "## Findings" in content
        assert "## Key Takeaways" in content
        assert "## Sources" in content

    @pytest.mark.asyncio
    async def test_partial_report_includes_note(self, tmp_path):
        """Partial reports include a note about incompleteness."""
        gen = MarkdownReportGenerator(output_directory=str(tmp_path))
        payload = GenerateReportPayload(
            session_id="test-session",
            original_query="test query",
            findings="Partial findings available.",
            sources=[],
            subtopics=["Topic"],
            remaining_gaps=["What about X?", "How does Y work?"],
            is_partial=True,
            methodology_context={"iterations_completed": 1},
        )

        metadata = await gen.generate(payload)
        content = Path(metadata.file_path).read_text()

        assert "partial report" in content.lower()
        assert "## Remaining Gaps" in content
        assert "What about X?" in content

    @pytest.mark.asyncio
    async def test_creates_output_directory(self, tmp_path):
        """Output directory is created if it doesn't exist."""
        output = tmp_path / "new" / "reports"
        gen = MarkdownReportGenerator(output_directory=str(output))
        payload = GenerateReportPayload(
            session_id="test",
            original_query="test",
            findings="Some findings here.",
            sources=[],
            subtopics=["test"],
            methodology_context={},
        )

        metadata = await gen.generate(payload)
        assert Path(metadata.file_path).exists()
        assert output.exists()

    @pytest.mark.asyncio
    async def test_methodology_section_content(self, tmp_path):
        """Methodology section includes research context."""
        gen = MarkdownReportGenerator(output_directory=str(tmp_path))
        payload = GenerateReportPayload(
            session_id="test",
            original_query="test methodology",
            findings="Findings content here.",
            sources=[],
            subtopics=["test"],
            methodology_context={
                "iterations_completed": 3,
                "total_sources_consulted": 12,
                "tools_used": ["Tavily Search", "Tavily Extract", "Tavily Crawl"],
                "elapsed_time_ms": 120000,
            },
        )

        metadata = await gen.generate(payload)
        content = Path(metadata.file_path).read_text()

        assert "3" in content  # iterations
        assert "12" in content  # sources
        assert "Tavily Search" in content

    @pytest.mark.asyncio
    async def test_sources_formatted_as_links(self, tmp_path):
        """Source citations include markdown links."""
        gen = MarkdownReportGenerator(output_directory=str(tmp_path))
        payload = GenerateReportPayload(
            session_id="test",
            original_query="test sources",
            findings="Findings referencing sources.",
            sources=[
                {"url": "https://example.com", "title": "Example Site", "relevance_context": "Primary source"},
                {"url": "https://docs.python.org", "title": "Python Docs", "relevance_context": "Reference material"},
            ],
            subtopics=["test"],
            methodology_context={},
        )

        metadata = await gen.generate(payload)
        content = Path(metadata.file_path).read_text()

        assert "[Example Site](https://example.com)" in content
        assert "[Python Docs](https://docs.python.org)" in content
        assert "Primary source" in content
