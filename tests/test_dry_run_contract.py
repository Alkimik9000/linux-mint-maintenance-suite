"""End-to-end dry-run, summary, and notification contracts on FakeHostRuntime."""

from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path

from mint_maintainer.model import RunConfig
from mint_maintainer.pipeline import runPipeline
from mint_maintainer.runtime import CommandResult, FakeHostRuntime


def _fullToolsFakeHost(*, dry_run: bool) -> FakeHostRuntime:
    host = FakeHostRuntime(
        dry_run=dry_run,
        existing_commands={
            "timeshift": True,
            "brew": True,
            "apt-mark": True,
            "dpkg-query": True,
            "dpkg": True,
            "flatpak": True,
            "snap": True,
            "pipx": True,
            "fwupdmgr": True,
            "journalctl": True,
            "smartctl": True,
            "gnome-extensions": True,
            "docker": True,
            "updatedb": True,
            "bleachbit": True,
            "fstrim": True,
            "systemctl": True,
            "nvidia-smi": True,
            "notify-send": True,
        },
        environ={"XDG_CURRENT_DESKTOP": "X-Cinnamon", "HOME": "/home/testuser"},
        path_contents={
            "/etc/os-release": 'PRETTY_NAME="Linux Mint 22"\n',
            "/timeshift/snapshots": "",
            "/timeshift/snapshots/2026-01-01_00-00-00/info.json": '{"comments":""}',
            "/home/testuser/Applications/My App.AppImage": "",
        },
        dir_listings={
            "/timeshift/snapshots": ["2026-01-01_00-00-00"],
            "/opt": ["pdfstudio2024"],
        },
        json_store={
            "/timeshift/snapshots/2026-01-01_00-00-00/info.json": {"comments": ""},
        },
        query_responses={
            "timeshift --list": CommandResult(
                True, 0, "Backend : RSYNC\nSnapshot location : /timeshift\n", ""
            ),
            "apt list --upgradable": CommandResult(True, 0, "Listing...\n", ""),
            "apt-get -s dist-upgrade": CommandResult(True, 0, "", ""),
            "flatpak remote-list": CommandResult(True, 0, "flathub\tsystem\n", ""),
            "flatpak list --app": CommandResult(True, 0, "com.spotify.Client\n", ""),
            "snap get system refresh.retain": CommandResult(True, 0, "2\n", ""),
            "snap list --all": CommandResult(True, 0, "Name Version Rev Tracking Publisher Notes\n", ""),
            "pipx list --short": CommandResult(True, 0, "ruff 0.1.0\n", ""),
            "fwupdmgr get-updates": CommandResult(False, 2, "No updates available\n", ""),
            "journalctl --disk-usage": CommandResult(
                True, 0, "Archived and active journals take up 120.0M in the file system.\n", ""
            ),
            "journalctl -p 3": CommandResult(True, 0, "-- No entries --\n", ""),
            "dpkg -l": CommandResult(True, 0, "ii  linux-image-6.8.0-45-generic  6.8  amd64\n", ""),
            "lsblk -ndo TYPE,NAME": CommandResult(True, 0, "disk nvme0n1\ndisk zram0\n", ""),
            "smartctl -H /dev/nvme0n1": CommandResult(
                True, 0, "SMART overall-health self-assessment test result: PASSED\n", ""
            ),
            "gnome-extensions list --enabled": CommandResult(True, 0, "dash-to-dock\n", ""),
            "docker info": CommandResult(True, 0, "Server Version: 27.0\n", ""),
            "docker ps -a -q -f status=exited": CommandResult(True, 0, "deadbeef\n", ""),
            "nvidia-smi": CommandResult(
                True, 0, "550.120, NVIDIA GeForce RTX 3070, 8192 MiB, 42\n", ""
            ),
            "dpkg-query -W -f=${Status} unattended-upgrades": CommandResult(
                True, 0, "install ok installed", ""
            ),
            "apt-config dump": CommandResult(
                True, 0, 'APT::Periodic::Unattended-Upgrade "1";\n', ""
            ),
        },
    )
    return host


class TestDryRunContract(unittest.TestCase):
    def test_all_21_chapters_dry_run_zero_unblocked_mutations(self) -> None:
        host = _fullToolsFakeHost(dry_run=True)
        sink = io.StringIO()
        results = runPipeline(host, RunConfig(dry_run=True), sink=sink)
        self.assertEqual(len(results), 20)
        mutating = [
            rec
            for rec in host.getCommandLog()
            if rec.kind in ("exec_root", "exec_user", "mutate_json")
        ]
        self.assertTrue(len(mutating) >= 10)
        self.assertTrue(all(rec.dry_run_blocked for rec in mutating))
        notify_calls = [rec for rec in mutating if "notify-send" in rec.argv]
        self.assertEqual(notify_calls, [])

        text: str = sink.getvalue()
        self.assertIn("Test Run (no changes will be made)", text)
        self.assertIn("Linux Mint 22 with X-Cinnamon", text)
        self.assertNotIn("Deferred", text)
        self.assertNotIn("Port pending", text)
        self.assertNotIn("GTX 1080", text)

    def test_live_pipeline_sends_notify_via_exec_user(self) -> None:
        host = _fullToolsFakeHost(dry_run=False)
        sink = io.StringIO()
        results = runPipeline(host, RunConfig(dry_run=False, only_chapters=[2]), sink=sink)
        self.assertEqual(len(results), 1)
        notify_calls = [
            rec
            for rec in host.getCommandLog()
            if rec.kind == "exec_user" and "notify-send" in rec.argv
        ]
        self.assertEqual(len(notify_calls), 1)
        self.assertFalse(notify_calls[0].dry_run_blocked)

    def test_report_dir_writes_file_even_in_dry_run(self) -> None:
        host = FakeHostRuntime(
            dry_run=True,
            path_contents={"/etc/os-release": 'PRETTY_NAME="Linux Mint 22"\n'},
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
