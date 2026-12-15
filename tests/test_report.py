"""ReportRenderer golden-ish behavioral tests (pure, no disk/OS)."""

from __future__ import annotations

import io
import unittest
from datetime import datetime

from mint_maintainer.model import ChapterOutcome, ChapterResult, ChapterSpec, RunMetrics
from mint_maintainer.report import ReportRenderer, outcomeToStatus
from mint_maintainer.utils import STATUS_ATTENTION, STATUS_SUCCESS


class TestReportRenderer(unittest.TestCase):
    def test_outcome_status_mapping(self) -> None:
        self.assertEqual(outcomeToStatus(ChapterOutcome.SUCCESS), STATUS_SUCCESS)
        self.assertEqual(
            outcomeToStatus(ChapterOutcome.ATTENTION),
            STATUS_ATTENTION,
        )

    def test_welcome_includes_all_toc_entries(self) -> None:
        sink = io.StringIO()
        renderer = ReportRenderer(sink=sink)
        specs = [
            ChapterSpec(
                num=i,
                slug="s" + str(i),
                title="T" + str(i),
                toc_label="Label " + str(i),
                summary_label="Sum " + str(i),
                required_tool=None,
                on_missing="skip",
            )
            for i in range(1, 22)
        ]
        renderer.writeWelcome(
            specs,
            dry_run=True,
            system_label="Linux Mint 22",
            desktop_label="X-Cinnamon",
            report_path=None,
            now=datetime(2026, 3, 15, 9, 30, 0),
        )
        text: str = renderer.getText()
        self.assertIn("Test Run (no changes will be made)", text)
        self.assertIn("Linux Mint 22 with X-Cinnamon", text)
        self.assertIn("1. Label 1", text)
        self.assertIn("21. Label 21", text)
        self.assertNotIn("NVIDIA GTX 1080", text)
        self.assertNotIn("GNOME desktop", text)

    def test_summary_counts_attention_and_space(self) -> None:
        sink = io.StringIO()
        renderer = ReportRenderer(sink=sink)
        results = [
            ChapterResult(
                num=1,
                slug="timeshift",
                summary_label="Safety Checkpoint",
                outcome=ChapterOutcome.SUCCESS,
                notes="ok",
            ),
            ChapterResult(
                num=3,
                slug="apt",
                summary_label="System Updates",
                outcome=ChapterOutcome.ATTENTION,
                notes="locked",
            ),
        ]
        metrics = RunMetrics(
            initial_free_bytes=10 * 1024 * 1024 * 1024,
            final_free_bytes=12 * 1024 * 1024 * 1024,
            reboot_required=True,
            system_label="Linux Mint 22",
            desktop_label="X-Cinnamon",
        )
        renderer.writeSummary(results, metrics, None)
        text: str = renderer.getText()
        self.assertIn("Freed up approximately 2048MB", text)
        self.assertIn("IMPORTANT: A restart is required", text)
        self.assertIn("good shape overall", text)

    def test_summary_table_rows_not_wrapped_at_72_cols(self) -> None:
        sink = io.StringIO()
        renderer = ReportRenderer(sink=sink)
        results = [
            ChapterResult(
                num=3,
                slug="apt",
                summary_label="System Updates",
                outcome=ChapterOutcome.SUCCESS,
                notes="Updated & freed 128MB",
            ),
        ]
        metrics = RunMetrics(
            initial_free_bytes=10 * 1024 * 1024 * 1024,
            final_free_bytes=10 * 1024 * 1024 * 1024,
            reboot_required=False,
            system_label="Linux Mint 22",
            desktop_label="X-Cinnamon",
        )
        renderer.writeSummary(results, metrics, None)
        lines = renderer.getText().splitlines()
        matching = [ln for ln in lines if ln.startswith("System Updates")]
        self.assertEqual(len(matching), 1)
        self.assertGreater(len(matching[0]), 72)
        self.assertIn("Updated & freed 128MB", matching[0])


if __name__ == "__main__":
    unittest.main()
