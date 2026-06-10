"""In-memory test double for ReportGenerator."""

from __future__ import annotations

from datetime import datetime, timezone

from ..domain.entities import ReportMetadata
from ..domain.ports import GenerateReportPayload, ReportGenerator


class InMemoryReportGenerator(ReportGenerator):
    """In-memory report generator for testing.

    Records calls and returns pre-configured metadata without writing files.
    """

    def __init__(self) -> None:
        self.calls: list[GenerateReportPayload] = []
        self.error: Exception | None = None
        self.generated_path: str = "/tmp/test-report.md"

    async def generate(self, payload: GenerateReportPayload) -> ReportMetadata:
        """Record the call and return mock metadata."""
        self.calls.append(payload)

        if self.error:
            raise self.error

        return ReportMetadata(
            report_id=payload.session_id,
            filename="2024-01-01_test-query.md",
            output_directory="/tmp",
            file_path=self.generated_path,
            written_at=datetime.now(timezone.utc),
            file_size_bytes=1024,
            query_slug="test-query",
        )
