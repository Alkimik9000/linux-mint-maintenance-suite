"""Behavioral tests for Safety Core & Ecosystem chapters (Ch 1–9, 13, 20)."""

from __future__ import annotations

import unittest
from pathlib import Path
from typing import List

from mint_maintainer.chapters import (
    runAptUpdates,
    runAutoUpdatesCheck,
    runFirmwareUpdates,
    runFlatpakUpdates,
    runGnomeExtensions,
    runHomebrewUpdates,
    runPackageSanity,
    runPythonToolsUpdates,
    runSnapUpdates,
    runStandaloneAppsCheck,
    runTimeshiftCheckpoint,
)
from mint_maintainer.model import ChapterOutcome, RunConfig
from mint_maintainer.runtime import CommandResult, FakeHostRuntime


def _say_collect(bucket: List[str]):
    def say(msg: str) -> None:
        bucket.append(msg)

    return say


class TestTimeshiftChapter(unittest.TestCase):
    def test_missing_timeshift_is_attention(self) -> None:
        host = FakeHostRuntime(dry_run=True)
        result = runTimeshiftCheckpoint(host, RunConfig(dry_run=True), _say_collect([]))
        self.assertEqual(result.outcome, ChapterOutcome.ATTENTION)
        self.assertIn("not installed", result.notes.lower())

    def test_btrfs_backend_attention(self) -> None:
        host = FakeHostRuntime(
            dry_run=True,
            existing_commands={"timeshift": True},
            query_responses={
                "timeshift --list": CommandResult(True, 0, "Backend             : BTRFS\n", "")
            },
        )
        result = runTimeshiftCheckpoint(host, RunConfig(dry_run=True), _say_collect([]))
        self.assertEqual(result.outcome, ChapterOutcome.ATTENTION)
        self.assertIn("BTRFS", result.notes)

    def test_rsync_annotates_info_json_idempotently(self) -> None:
        snap_root = "/timeshift"
        snap_dir = snap_root + "/snapshots"
        snap_name = "2026-03-15_09-00-00"
        info_path = snap_dir + "/" + snap_name + "/info.json"
        host = FakeHostRuntime(
            dry_run=False,
            existing_commands={"timeshift": True},
            dir_listings={snap_dir: [snap_name], snap_root: ["snapshots"]},
            path_contents={snap_dir: "", info_path: '{"comments":"old note"}'},
            json_store={info_path: {"comments": "old note"}},
            query_responses={
                "timeshift --list": CommandResult(
                    True, 0, "Backend : RSYNC\nSnapshot location : /timeshift\n", ""
                )
            },
        )
        result = runTimeshiftCheckpoint(host, RunConfig(dry_run=False), _say_collect([]))
        self.assertEqual(result.outcome, ChapterOutcome.SUCCESS)
        comments = str(host.json_store[info_path]["comments"])
        self.assertIn("mint-maintainer-marker: v1", comments)
        self.assertIn("old note", comments)

        result2 = runTimeshiftCheckpoint(host, RunConfig(dry_run=False), _say_collect([]))
        self.assertEqual(result2.outcome, ChapterOutcome.SUCCESS)
        self.assertEqual(result2.notes, "Checkpoint already marked")

    def test_dry_run_blocks_json_mutation(self) -> None:
        snap_dir = "/timeshift/snapshots"
        snap_name = "2026-03-15_09-00-00"
        info_path = snap_dir + "/" + snap_name + "/info.json"
        host = FakeHostRuntime(
            dry_run=True,
            existing_commands={"timeshift": True},
            dir_listings={snap_dir: [snap_name]},
            path_contents={snap_dir: "", info_path: '{"comments":""}'},
            json_store={info_path: {"comments": ""}},
            query_responses={
                "timeshift --list": CommandResult(
                    True, 0, "Backend : RSYNC\nSnapshot location : /timeshift\n", ""
                )
            },
        )
        result = runTimeshiftCheckpoint(host, RunConfig(dry_run=True), _say_collect([]))
        self.assertEqual(result.outcome, ChapterOutcome.SUCCESS)
        blocked = [
            r for r in host.getCommandLog() if r.kind == "mutate_json" and r.dry_run_blocked
        ]
        self.assertEqual(len(blocked), 1)
        self.assertEqual(host.json_store[info_path]["comments"], "")


class TestHomebrewChapter(unittest.TestCase):
    def test_optional_when_missing(self) -> None:
        host = FakeHostRuntime(dry_run=True)
        result = runHomebrewUpdates(host, RunConfig(dry_run=True), _say_collect([]))
        self.assertEqual(result.outcome, ChapterOutcome.SUCCESS)
        self.assertIn("optional", result.notes.lower())

    def test_exec_user_for_brew(self) -> None:
        host = FakeHostRuntime(dry_run=False, existing_commands={"brew": True})
        result = runHomebrewUpdates(host, RunConfig(dry_run=False), _say_collect([]))
        self.assertEqual(result.outcome, ChapterOutcome.SUCCESS)
        kinds = [rec.kind for rec in host.getCommandLog()]
        self.assertIn("exec_user", kinds)
        self.assertNotIn("exec_root", kinds)


class TestAptChapter(unittest.TestCase):
    def test_dry_run_never_runs_fix_broken_or_upgrade(self) -> None:
        host = FakeHostRuntime(
            dry_run=True,
            query_responses={
                "apt list --upgradable": CommandResult(
                    True, 0, "Listing...\nzlib1g/now 1 upgradable from 0\n", ""
                ),
                "apt-get -s dist-upgrade": CommandResult(True, 0, "", ""),
            },
        )
        result = runAptUpdates(host, RunConfig(dry_run=True), _say_collect([]))
        self.assertEqual(result.outcome, ChapterOutcome.SUCCESS)
        mutating = [
            rec
            for rec in host.getCommandLog()
            if rec.kind in ("exec_root", "exec_user", "mutate_json")
        ]
        self.assertTrue(mutating)
        self.assertTrue(all(rec.dry_run_blocked for rec in mutating))
        joined = " ".join(" ".join(rec.argv) for rec in mutating)
        self.assertIn("apt-get update", joined)
        self.assertNotIn("apt-get -f install", joined)

    def test_live_uses_dist_upgrade_without_allow_downgrades(self) -> None:
        host = FakeHostRuntime(
            dry_run=False,
            query_responses={
                "apt list --upgradable": CommandResult(
                    True, 0, "Listing...\npkg/now 1 upgradable from 0\n", ""
                ),
                "apt-get -s dist-upgrade": CommandResult(True, 0, "Inst pkg", ""),
                "env DEBIAN_FRONTEND=noninteractive apt-get update": CommandResult(True, 0, "", ""),
                "env DEBIAN_FRONTEND=noninteractive apt-get -f install -y": CommandResult(
                    True, 0, "0 upgraded, 0 newly installed", ""
                ),
                "env DEBIAN_FRONTEND=noninteractive apt-get dist-upgrade -y": CommandResult(
                    True, 0, "done", ""
                ),
                "env DEBIAN_FRONTEND=noninteractive apt-get autoremove --purge -y": CommandResult(
                    True, 0, "", ""
                ),
                "env DEBIAN_FRONTEND=noninteractive apt-get clean": CommandResult(True, 0, "", ""),
            },
        )
        result = runAptUpdates(host, RunConfig(dry_run=False), _say_collect([]))
        self.assertEqual(result.outcome, ChapterOutcome.SUCCESS)
        joined = " | ".join(" ".join(rec.argv) for rec in host.getCommandLog())
        self.assertIn("dist-upgrade", joined)
        self.assertNotIn("--allow-downgrades", joined)
        self.assertIn("DEBIAN_FRONTEND=noninteractive", joined)


class TestPackageSanityChapter(unittest.TestCase):
    def test_skips_when_non_apt_host(self) -> None:
        host = FakeHostRuntime(dry_run=True)
        res = runPackageSanity(host, RunConfig(dry_run=True), _say_collect([]))
        self.assertEqual(res.outcome, ChapterOutcome.SKIPPED)

    def test_purges_residual_rc_configs_and_reports_holds_without_deborphan_install(self) -> None:
        host = FakeHostRuntime(
            dry_run=False,
            existing_commands={"apt-mark": True, "dpkg-query": True},
            query_responses={
                "apt-mark showhold": CommandResult(True, 0, "linux-image-held\n", ""),
                "dpkg-query -W": CommandResult(
                    True, 0, "ii \tbash\nrc \tfoo-pkg\nrc \tbar-pkg\n", ""
                ),
            },
        )
        msgs: List[str] = []
        res = runPackageSanity(host, RunConfig(dry_run=False), _say_collect(msgs))
        self.assertEqual(res.outcome, ChapterOutcome.SUCCESS)
        self.assertEqual(res.notes, "Purged 2 residual configs")
        execs = [r for r in host.getCommandLog() if r.kind == "exec_root"]
        self.assertEqual(len(execs), 1)
        self.assertIn("dpkg --purge foo-pkg bar-pkg", " ".join(execs[0].argv))
        self.assertNotIn("deborphan", " ".join(" ".join(r.argv) for r in host.getCommandLog()))
        self.assertIn("linux-image-held", "\n".join(msgs))


class TestFlatpakSnapPythonChapters(unittest.TestCase):
    def test_flatpak_missing_no_remotes_and_live_update(self) -> None:
        res_missing = runFlatpakUpdates(FakeHostRuntime(), RunConfig(), _say_collect([]))
        self.assertEqual(res_missing.outcome, ChapterOutcome.SUCCESS)
        self.assertIn("optional", res_missing.notes.lower())

        host_no_remote = FakeHostRuntime(
            existing_commands={"flatpak": True},
            query_responses={"flatpak remote-list": CommandResult(True, 0, "", "")},
        )
        res_unconf = runFlatpakUpdates(host_no_remote, RunConfig(), _say_collect([]))
        self.assertEqual(res_unconf.outcome, ChapterOutcome.ATTENTION)

        host_live = FakeHostRuntime(
            existing_commands={"flatpak": True},
            query_responses={
                "flatpak remote-list": CommandResult(True, 0, "flathub\tsystem\n", ""),
                "flatpak list --app": CommandResult(True, 0, "org.app.One\norg.app.Two\n", ""),
            },
        )
        res_ok = runFlatpakUpdates(host_live, RunConfig(), _say_collect([]))
        self.assertEqual(res_ok.outcome, ChapterOutcome.SUCCESS)
        self.assertEqual(res_ok.notes, "2 apps updated")
        user_cmds = [" ".join(r.argv) for r in host_live.getCommandLog() if r.kind == "exec_user"]
        self.assertIn("flatpak update -y", user_cmds)
        self.assertIn("flatpak uninstall --unused -y", user_cmds)

    def test_snap_sets_retain_and_removes_disabled_revisions(self) -> None:
        snap_table = (
            "Name    Version   Rev  Tracking       Publisher   Notes\n"
            "firefox 130.0     101  latest/stable  mozilla     -\n"
            "firefox 129.0     100  latest/stable  mozilla     disabled\n"
            "core22  202409    42   latest/stable  canonical   disabled,core\n"
        )
        host = FakeHostRuntime(
            dry_run=False,
            existing_commands={"snap": True},
            query_responses={
                "snap get system refresh.retain": CommandResult(True, 0, "3\n", ""),
                "snap list --all": CommandResult(True, 0, snap_table, ""),
            },
        )
        res = runSnapUpdates(host, RunConfig(dry_run=False), _say_collect([]))
        self.assertEqual(res.outcome, ChapterOutcome.SUCCESS)
        self.assertEqual(res.notes, "Updated & cleaned 2 old revisions")
        root_cmds = [" ".join(r.argv) for r in host.getCommandLog() if r.kind == "exec_root"]
        self.assertIn("snap set system refresh.retain=2", root_cmds)
        self.assertIn("snap refresh", root_cmds)
        self.assertIn("snap remove firefox --revision=100", root_cmds)
        self.assertIn("snap remove core22 --revision=42", root_cmds)

    def test_python_pipx_default_no_install_vs_opt_in(self) -> None:
        host_default = FakeHostRuntime(dry_run=False, existing_commands={"apt-get": True})
        res_default = runPythonToolsUpdates(host_default, RunConfig(), _say_collect([]))
        self.assertEqual(res_default.outcome, ChapterOutcome.SUCCESS)
        self.assertEqual(res_default.notes, "Not installed (optional)")
        self.assertEqual([r for r in host_default.getCommandLog() if r.kind == "exec_root"], [])

        host_optin = FakeHostRuntime(dry_run=False, existing_commands={"apt-get": True})
        runPythonToolsUpdates(
            host_optin, RunConfig(install_missing_tools=True), _say_collect([])
        )
        root_cmds = [" ".join(r.argv) for r in host_optin.getCommandLog() if r.kind == "exec_root"]
        self.assertTrue(any("apt-get install -y pipx" in cmd for cmd in root_cmds))

        host_user = FakeHostRuntime(
            dry_run=False,
            existing_commands={"pipx": True},
            query_responses={"pipx list --short": CommandResult(True, 0, "black 24.0\n", "")},
        )
        res_user = runPythonToolsUpdates(host_user, RunConfig(), _say_collect([]))
        self.assertEqual(res_user.notes, "1 pipx apps updated")
        self.assertIn("exec_user", [r.kind for r in host_user.getCommandLog()])


class TestStandaloneFirmwareGnomeAutoUpdates(unittest.TestCase):
    def test_standalone_spaces_and_opt_pdfstudio_glob_fix(self) -> None:
        host = FakeHostRuntime(
            environ={"HOME": "/home/alice"},
            path_contents={
                "/home/alice/Downloads/My App.AppImage": "",
                "/home/alice/Applications/a/b/c/TooDeep.AppImage": "",
            },
            dir_listings={"/opt": ["pdfstudio2024", "Obsidian"]},
        )
        msgs: List[str] = []
        res = runStandaloneAppsCheck(host, RunConfig(), _say_collect(msgs))
        self.assertEqual(res.outcome, ChapterOutcome.SUCCESS)
        self.assertEqual(res.notes, "Found 1 AppImages, 2 /opt apps")
        joined = "\n".join(msgs)
        self.assertIn("My App", joined)
        self.assertNotIn("TooDeep", joined)
        self.assertIn("PDF Studio", joined)
        self.assertIn("Obsidian", joined)

        res_empty = runStandaloneAppsCheck(FakeHostRuntime(), RunConfig(), _say_collect([]))
        self.assertEqual(res_empty.notes, "None found")

    def test_firmware_exit_code_two_and_live_update(self) -> None:
        res_skip = runFirmwareUpdates(FakeHostRuntime(), RunConfig(), _say_collect([]))
        self.assertEqual(res_skip.outcome, ChapterOutcome.SKIPPED)

        host_up_to_date = FakeHostRuntime(
            dry_run=False,
            existing_commands={"fwupdmgr": True},
            query_responses={
                "fwupdmgr refresh": CommandResult(False, 2, "Metadata already fresh", ""),
                "fwupdmgr get-updates": CommandResult(False, 2, "No updates available", ""),
            },
        )
        res_fresh = runFirmwareUpdates(host_up_to_date, RunConfig(), _say_collect([]))
        self.assertEqual(res_fresh.outcome, ChapterOutcome.SUCCESS)
        self.assertEqual(res_fresh.notes, "All up to date")

        host_update = FakeHostRuntime(
            dry_run=False,
            existing_commands={"fwupdmgr": True},
            query_responses={
                "fwupdmgr refresh": CommandResult(True, 0, "", ""),
                "fwupdmgr get-updates": CommandResult(True, 0, "UEFI dbx 2024", ""),
                "fwupdmgr update -y": CommandResult(True, 0, "Updated", ""),
            },
        )
        res_upd = runFirmwareUpdates(host_update, RunConfig(), _say_collect([]))
        self.assertEqual(res_upd.outcome, ChapterOutcome.SUCCESS)
        self.assertEqual(res_upd.notes, "Updates installed - restart needed")

    def test_gnome_extensions_user_update(self) -> None:
        host = FakeHostRuntime(
            dry_run=False,
            existing_commands={"gnome-extensions": True},
            query_responses={
                "gnome-extensions list --enabled": CommandResult(True, 0, "ext1\next2\n", "")
            },
        )
        res = runGnomeExtensions(host, RunConfig(), _say_collect([]))
        self.assertEqual(res.outcome, ChapterOutcome.SUCCESS)
        self.assertEqual(res.notes, "2 extensions updated")
        self.assertIn("exec_user", [r.kind for r in host.getCommandLog()])

    def test_auto_updates_missing_disabled_and_enabled(self) -> None:
        host_missing = FakeHostRuntime(
            existing_commands={"dpkg-query": True},
            query_responses={
                "dpkg-query -W -f=${Status} unattended-upgrades": CommandResult(
                    False, 1, "", "no packages found"
                )
            },
        )
        self.assertEqual(
            runAutoUpdatesCheck(host_missing, RunConfig(), _say_collect([])).outcome,
            ChapterOutcome.ATTENTION,
        )

        host_disabled = FakeHostRuntime(
            existing_commands={"dpkg-query": True},
            query_responses={
                "dpkg-query -W -f=${Status} unattended-upgrades": CommandResult(
                    True, 0, "install ok installed", ""
                ),
                "apt-config dump": CommandResult(
                    True, 0, 'APT::Periodic::Unattended-Upgrade "0";\n', ""
                ),
            },
        )
        res_dis = runAutoUpdatesCheck(host_disabled, RunConfig(), _say_collect([]))
        self.assertEqual(res_dis.outcome, ChapterOutcome.ATTENTION)
        self.assertEqual(res_dis.notes, "Auto-updates disabled")

        host_enabled = FakeHostRuntime(
            existing_commands={"dpkg-query": True},
            path_contents={
                "/var/log/unattended-upgrades/unattended-upgrades.log": "2026-12-10 06:00 INFO ok\n"
            },
            query_responses={
                "dpkg-query -W -f=${Status} unattended-upgrades": CommandResult(
                    True, 0, "install ok installed", ""
                ),
                "apt-config dump": CommandResult(
                    True, 0, 'APT::Periodic::Unattended-Upgrade "1";\n', ""
                ),
            },
        )
        msgs: List[str] = []
        res_en = runAutoUpdatesCheck(host_enabled, RunConfig(), _say_collect(msgs))
        self.assertEqual(res_en.outcome, ChapterOutcome.SUCCESS)
        self.assertIn("2026-12-10", "\n".join(msgs))


class TestPathHelpers(unittest.TestCase):
    def test_path_object_roundtrip(self) -> None:
        host = FakeHostRuntime()
        self.assertFalse(host.pathExists(Path("/nope")))


if __name__ == "__main__":
    unittest.main()
