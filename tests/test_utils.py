"""Pure utility behavior tests."""

from __future__ import annotations

import unittest

from mint_maintainer.utils import (
    buildMaintNote,
    detectDesktopLabel,
    detectOsLabel,
    formatBytesAsMb,
    hasMaintMarker,
    parseTimeshiftBackend,
    parseTimeshiftSnapshotLocation,
    prependComment,
    resolveReportDir,
    wrapText,
)


class TestUtils(unittest.TestCase):
    def test_wrap_text_respects_width(self) -> None:
        text: str = "word " * 30
        lines = wrapText(text, width=40)
        for line in lines:
            self.assertLessEqual(len(line), 40)

    def test_format_bytes_as_mb(self) -> None:
        self.assertEqual(formatBytesAsMb(5 * 1024 * 1024), 5)
        self.assertEqual(formatBytesAsMb(-2 * 1024 * 1024), -2)
        self.assertEqual(formatBytesAsMb(-1), 0)
        self.assertEqual(formatBytesAsMb(-(1024 * 1024) - 10), -1)

    def test_detect_os_label(self) -> None:
        raw: str = 'NAME="Linux Mint"\nPRETTY_NAME="Linux Mint 22"\n'
        self.assertEqual(detectOsLabel(raw), "Linux Mint 22")

    def test_detect_desktop_label(self) -> None:
        self.assertEqual(
            detectDesktopLabel({"XDG_CURRENT_DESKTOP": "X-Cinnamon:GNOME"}),
            "X-Cinnamon",
        )

    def test_parse_timeshift_backend_and_location(self) -> None:
        sample: str = (
            "Backend             : RSYNC\n"
            "Snapshot location   : /media/user/Backup/timeshift\n"
        )
        self.assertEqual(parseTimeshiftBackend(sample), "RSYNC")
        self.assertEqual(
            parseTimeshiftSnapshotLocation(sample),
            "/media/user/Backup/timeshift",
        )

    def test_maint_marker_idempotent(self) -> None:
        note: str = buildMaintNote()
        self.assertTrue(hasMaintMarker(note))
        once: str = prependComment(None, note)
        twice: str = prependComment(once, note)
        self.assertEqual(once, twice)

    def test_resolve_report_dir_dry_run_default_none(self) -> None:
        self.assertIsNone(resolveReportDir(None, True, False))

    def test_resolve_report_dir_explicit(self) -> None:
        path = resolveReportDir("/tmp/mint-reports", True, False)
        self.assertIsNotNone(path)
        assert path is not None
        self.assertEqual(str(path), "/tmp/mint-reports")


if __name__ == "__main__":
    unittest.main()
