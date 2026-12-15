"""End-to-end dry-run contract against FakeHostRuntime."""

from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path

from mint_maintainer.model import RunConfig
from mint_maintainer.pipeline import runPipeline
from mint_maintainer.runtime import CommandResult, FakeHostRuntime


class TestDryRunContract(unittest.TestCase):
    def test_pipeline_dry_run_zero_unblocked_mutations(self) -> None:
        host = FakeHostRuntime(
            dry_run=True,
            existing_commands={"timeshift": True, "brew": True},
            environ={
                "XDG_CURRENT_DESKTOP": "X-Cinnamon",
            },
            path_contents={
                "/etc/os-release": 'PRETTY_NAME="Linux Mint 22"\n',
            },
            dir_listings={
                "/timeshift/snapshots": ["2026-01-01_00-00-00"],
            },
            json_store={
                "/timeshift/snapshots/2026-01-01_00-00-00/info.json": {
                    "comments": "",
                },
            },
            query_responses={
                "timeshift --list": CommandResult(
                    True,
                    0,
                    "Backend : RSYNC\nSnapshot location : /timeshift\n",
                    "",
                ),
                "apt list --upgradable": CommandResult(
                    True,
                    0,
                    "Listing...\n",
                    "",
                ),
                "apt-get -s dist-upgrade": CommandResult(True, 0, "", ""),
            },
        )
        # Ensure snapshot paths resolve.
        host.path_contents["/timeshift/snapshots"] = ""
        host.path_contents[
            "/timeshift/snapshots/2026-01-01_00-00-00/info.json"
        ] = '{"comments":""}'

        sink = io.StringIO()
        results = runPipeline(
            host,
            RunConfig(dry_run=True, only_chapters=[1, 2, 3]),
            sink=sink,
        )
        self.assertEqual(len(results), 3)
        mutating = [
            rec
            for rec in host.getCommandLog()
            if rec.kind in ("exec_root", "exec_user", "mutate_json")
        ]
        self.assertTrue(len(mutating) >= 1)
        self.assertTrue(all(rec.dry_run_blocked for rec in mutating))
        text: str = sink.getvalue()
        self.assertIn("Test Run (no changes will be made)", text)
        self.assertIn("Linux Mint 22 with X-Cinnamon", text)
        self.assertNotIn("GTX 1080", text)

    def test_report_dir_writes_file_even_in_dry_run(self) -> None:
        host = FakeHostRuntime(
            dry_run=True,
            path_contents={
                "/etc/os-release": 'PRETTY_NAME="Linux Mint 22"\n',
            },
            environ={"XDG_CURRENT_DESKTOP": "GNOME"},
        )
        with tempfile.TemporaryDirectory() as tmp:
            sink = io.StringIO()
            runPipeline(
                host,
                RunConfig(
                    dry_run=True,
                    report_dir=tmp,
                    save_report=True,
                    only_chapters=[2],
                ),
                sink=sink,
            )
            reports = list(Path(tmp).glob("system-maintenance-report-*.txt"))
            self.assertEqual(len(reports), 1)
            body: str = reports[0].read_text(encoding="utf-8")
            self.assertIn("SYSTEM MAINTENANCE REPORT", body)


if __name__ == "__main__":
    unittest.main()
