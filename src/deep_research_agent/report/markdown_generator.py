"""Markdown report generator (CMP-005).

Implements the ReportGenerator interface, producing structured Markdown reports
and writing them to the filesystem.
"""

from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from pathlib import Path

from ..domain.entities import ReportMetadata
from ..domain.exceptions import ReportGenerationError, StructuredError
from ..domain.ports import GenerateReportPayload, ReportGenerator


class MarkdownReportGenerator(ReportGenerator):
    """Production report generator — writes Markdown reports to disk.

    BR-020: Unique filenames using timestamp + query slug.
    BR-021: All 5 sections must have substantive content.
    """

    def __init__(self, output_directory: str = ".") -> None:
        self._output_directory = output_directory

    async def generate(self, payload: GenerateReportPayload) -> ReportMetadata:
        """Generate a structured Markdown report and write to disk (API-007)."""
        # Generate the slug and filename
        query_slug = self._generate_slug(payload.original_query)
        filename = self._generate_filename(query_slug)
        output_dir = Path(self._output_directory)

        # Ensure output directory exists
        output_dir.mkdir(parents=True, exist_ok=True)

        # Handle filename collision (BR-020)
        file_path = output_dir / filename
        file_path = self._resolve_collision(file_path)
        filename = file_path.name

        # Build report content
        report_content = self._build_report(payload)

        # Validate report (BR-021)
        self._validate_report(report_content, payload.is_partial)

        # Write to disk
        try:
            file_path.write_text(report_content, encoding="utf-8")
        except OSError as e:
            raise ReportGenerationError(
                f"Failed to write report: {e}",
                structured=StructuredError(
                    what=f"Could not write report to {file_path}",
                    cause=str(e),
                    fix=f"Check that {self._output_directory} exists and is writable",
                ),
            ) from e

        file_size = file_path.stat().st_size

        return ReportMetadata(
            report_id=payload.session_id,
            filename=filename,
            output_directory=str(output_dir.resolve()),
            file_path=str(file_path.resolve()),
            written_at=datetime.now(timezone.utc),
            file_size_bytes=file_size,
            query_slug=query_slug,
        )

    def _generate_slug(self, query: str) -> str:
        """Generate a URL-safe slug from the query.

        BR-020: First 50 chars, lowercased, non-alphanumeric replaced with hyphens.
        """
        slug = query[:50].lower()
        slug = re.sub(r"[^a-z0-9]+", "-", slug)
        slug = slug.strip("-")
        return slug or "research"

    def _generate_filename(self, slug: str) -> str:
        """Generate filename: YYYY-MM-DD_<slug>.md (BR-020)."""
        date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        return f"{date_str}_{slug}.md"

    def _resolve_collision(self, file_path: Path) -> Path:
        """Resolve filename collision by appending numeric suffix (BR-020)."""
        if not file_path.exists():
            return file_path

        stem = file_path.stem
        suffix = file_path.suffix
        parent = file_path.parent

        counter = 1
        while True:
            new_path = parent / f"{stem}-{counter}{suffix}"
            if not new_path.exists():
                return new_path
            counter += 1

    def _build_report(self, payload: GenerateReportPayload) -> str:
        """Build the Markdown report content with all 5 required sections."""
        sections = []

        # Title
        sections.append(f"# Research Report: {payload.original_query}\n")

        if payload.is_partial:
            sections.append(
                "> **Note:** This is a partial report. Research was interrupted "
                "before completion (timeout or unrecoverable error).\n"
            )

        # Section 1: Executive Summary
        sections.append("## Executive Summary\n")
        sections.append(self._extract_executive_summary(payload) + "\n")

        # Section 2: Methodology
        sections.append("## Methodology\n")
        sections.append(self._build_methodology(payload) + "\n")

        # Section 3: Findings by Subtopic
        sections.append("## Findings\n")
        sections.append(self._build_findings(payload) + "\n")

        # Section 4: Key Takeaways
        sections.append("## Key Takeaways\n")
        sections.append(self._build_takeaways(payload) + "\n")

        # Section 5: Source Citations
        sections.append("## Sources\n")
        sections.append(self._build_citations(payload) + "\n")

        # Optional: Remaining gaps
        if payload.remaining_gaps:
            sections.append("## Remaining Gaps\n")
            for gap in payload.remaining_gaps:
                sections.append(f"- {gap}\n")
            sections.append("")

        return "\n".join(sections)

    def _extract_executive_summary(self, payload: GenerateReportPayload) -> str:
        """Extract executive summary from findings."""
        # Use first paragraph of findings or generate from content
        findings = payload.findings
        if not findings:
            return "Research findings are summarized below."

        # Take first meaningful paragraph
        paragraphs = [p.strip() for p in findings.split("\n\n") if p.strip()]
        if paragraphs:
            return paragraphs[0][:500]
        return findings[:500]

    def _build_methodology(self, payload: GenerateReportPayload) -> str:
        """Build the methodology section from context."""
        ctx = payload.methodology_context
        parts = ["This research was conducted using an automated deep research agent.\n"]

        if ctx.get("iterations_completed"):
            parts.append(
                f"- **Iterations completed:** {ctx['iterations_completed']}\n"
            )
        if ctx.get("total_sources_consulted"):
            parts.append(
                f"- **Sources consulted:** {ctx['total_sources_consulted']}\n"
            )
        if ctx.get("tools_used"):
            tools = ", ".join(ctx["tools_used"])
            parts.append(f"- **Tools used:** {tools}\n")
        if ctx.get("elapsed_time_ms"):
            elapsed_s = ctx["elapsed_time_ms"] / 1000
            parts.append(f"- **Research duration:** {elapsed_s:.1f} seconds\n")

        return "".join(parts)

    def _build_findings(self, payload: GenerateReportPayload) -> str:
        """Build findings organized by subtopic."""
        if not payload.findings:
            return "No findings available."

        parts = []
        # If findings are already structured, use as-is
        if payload.subtopics:
            # Try to split findings by subtopic headers
            findings_text = payload.findings
            for subtopic in payload.subtopics:
                parts.append(f"### {subtopic}\n")
                # Simple approach: include full findings under first subtopic
                # In production, the LLM output would be pre-structured

            parts.append(findings_text + "\n")
        else:
            parts.append(payload.findings + "\n")

        return "".join(parts)

    def _build_takeaways(self, payload: GenerateReportPayload) -> str:
        """Build key takeaways section."""
        # Extract key points from findings
        findings = payload.findings
        if not findings:
            return "- Research incomplete — see findings section for available information."

        # Simple extraction: first few sentences as takeaways
        sentences = [s.strip() for s in findings.split(".") if len(s.strip()) > 20]
        takeaways = sentences[:5]
        if not takeaways:
            return f"- {findings[:200]}"

        return "\n".join(f"- {t}." for t in takeaways)

    def _build_citations(self, payload: GenerateReportPayload) -> str:
        """Build source citations with relevance context."""
        if not payload.sources:
            return "No sources available."

        parts = []
        for i, source in enumerate(payload.sources, 1):
            url = source.get("url", "")
            title = source.get("title", url)
            context = source.get("relevance_context", "")
            parts.append(f"{i}. [{title}]({url})")
            if context:
                parts.append(f"   - {context}")
            parts.append("")

        return "\n".join(parts) if parts else "No sources available."

    def _validate_report(self, content: str, is_partial: bool) -> None:
        """Validate that report has all 5 required sections (BR-021)."""
        required_sections = [
            "## Executive Summary",
            "## Methodology",
            "## Findings",
            "## Key Takeaways",
            "## Sources",
        ]

        for section in required_sections:
            if section not in content:
                raise ReportGenerationError(
                    f"Report missing required section: {section}",
                    structured=StructuredError(
                        what=f"Generated report is missing: {section}",
                        cause="Insufficient data to populate the section",
                        fix="Ensure the research produced enough findings",
                    ),
                )
