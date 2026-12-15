"""Behavioral tests for Ch 1/2/3 against FakeHostRuntime."""

from __future__ import annotations

import unittest
from pathlib import Path
from typing import List

from mint_maintainer.chapters.apt_updates import runAptUpdates
from mint_maintainer.chapters.homebrew import runHomebrewUpdates
from mint_maintainer.chapters.timeshift import runTimeshiftCheckpoint
from mint_maintainer.model import ChapterOutcome, RunConfig
from mint_maintainer.runtime import CommandResult, FakeHostRuntime


def _say_collect(bucket: List[str]):
    def say(msg: str) -> None:
        bucket.append(msg)

    return say


class TestTimeshiftChapter(unittest.TestCase):
    def test_missing_timeshift_is_attention(self) -> None:
        host = FakeHostRuntime(dry_run=True)
        messages: List[str] = []
        result = runTimeshiftCheckpoint(
            host,
            RunConfig(dry_run=True),
            _say_collect(messages),
        )
        self.assertEqual(result.outcome, ChapterOutcome.ATTENTION)
        self.assertIn("not installed", result.notes.lower())

    def test_btrfs_backend_attention(self) -> None:
        host = FakeHostRuntime(
            dry_run=True,
            existing_commands={"timeshift": True},
            query_responses={
                "timeshift --list": CommandResult(
                    True,
                    0,
                    "Backend             : BTRFS\n",
                    "",
                ),
            },
        )
        result = runTimeshiftCheckpoint(
            host,
            RunConfig(dry_run=True),
            _say_collect([]),
        )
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
            dir_listings={
                snap_dir: [snap_name],
                snap_root: ["snapshots"],
            },
            path_contents={
                snap_dir: "",
                snap_root + "/snapshots": "",
            },
            json_store={
                info_path: {"comments": "old note"},
            },
            query_responses={
                "timeshift --list": CommandResult(
                    True,
                    0,
                    (
                        "Backend             : RSYNC\n"
                        "Snapshot location   : /timeshift\n"
                    ),
                    "",
                ),
            },
        )
        # Make pathExists see snapshots dir + info.json
        host.dir_listings[snap_root + "/snapshots"] = [snap_name]
        host.path_contents[snap_root + "/snapshots"] = ""
        host.path_contents[info_path] = '{"comments":"old note"}'

        result = runTimeshiftCheckpoint(
            host,
            RunConfig(dry_run=False),
            _say_collect([]),
        )
        self.assertEqual(result.outcome, ChapterOutcome.SUCCESS)
        comments: str = str(host.json_store[info_path]["comments"])
        self.assertIn("mint-maintainer-marker: v1", comments)
        self.assertIn("old note", comments)

        # Second run must not stack another marker block.
        result2 = runTimeshiftCheckpoint(
            host,
            RunConfig(dry_run=False),
            _say_collect([]),
        )
        self.assertEqual(result2.outcome, ChapterOutcome.SUCCESS)
        self.assertEqual(result2.notes, "Checkpoint already marked")
        self.assertEqual(
            comments.count("mint-maintainer-marker: v1"),
            1,
        )

    def test_dry_run_blocks_json_mutation(self) -> None:
        snap_root = "/timeshift"
        snap_dir = snap_root + "/snapshots"
        snap_name = "2026-03-15_09-00-00"
        info_path = snap_dir + "/" + snap_name + "/info.json"
        host = FakeHostRuntime(
            dry_run=True,
            existing_commands={"timeshift": True},
            dir_listings={snap_dir: [snap_name]},
            path_contents={
                snap_dir: "",
                info_path: '{"comments":""}',
            },
            json_store={info_path: {"comments": ""}},
            query_responses={
                "timeshift --list": CommandResult(
                    True,
                    0,
                    "Backend : RSYNC\nSnapshot location : /timeshift\n",
                    "",
                ),
            },
        )
        result = runTimeshiftCheckpoint(
            host,
            RunConfig(dry_run=True),
            _say_collect([]),
        )
        self.assertEqual(result.outcome, ChapterOutcome.SUCCESS)
        blocked = [
            rec
            for rec in host.getCommandLog()
            if rec.kind == "mutate_json" and rec.dry_run_blocked
        ]
        self.assertEqual(len(blocked), 1)
        self.assertEqual(host.json_store[info_path]["comments"], "")


class TestHomebrewChapter(unittest.TestCase):
    def test_optional_when_missing(self) -> None:
        host = FakeHostRuntime(dry_run=True)
        result = runHomebrewUpdates(
            host,
            RunConfig(dry_run=True),
            _say_collect([]),
        )
        self.assertEqual(result.outcome, ChapterOutcome.SUCCESS)
        self.assertIn("optional", result.notes.lower())

    def test_exec_user_for_brew(self) -> None:
        host = FakeHostRuntime(
            dry_run=False,
            existing_commands={"brew": True},
        )
        result = runHomebrewUpdates(
            host,
            RunConfig(dry_run=False),
            _say_collect([]),
        )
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
                    True,
                    0,
                    "Listing...\nzlib1g/now 1 upgradable from 0\n",
                    "",
                ),
                "apt-get -s dist-upgrade": CommandResult(True, 0, "", ""),
            },
        )
        result = runAptUpdates(
            host,
            RunConfig(dry_run=True),
            _say_collect([]),
        )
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
                    True,
                    0,
                    "Listing...\npkg/now 1 upgradable from 0\n",
                    "",
                ),
                "apt-get -s dist-upgrade": CommandResult(True, 0, "Inst pkg", ""),
                "env DEBIAN_FRONTEND=noninteractive apt-get update": CommandResult(
                    True, 0, "", ""
                ),
                "env DEBIAN_FRONTEND=noninteractive apt-get -f install -y": CommandResult(
                    True, 0, "0 upgraded, 0 newly installed", ""
                ),
                "env DEBIAN_FRONTEND=noninteractive apt-get dist-upgrade -y": CommandResult(
                    True, 0, "done", ""
                ),
                "env DEBIAN_FRONTEND=noninteractive apt-get autoremove --purge -y": CommandResult(
                    True, 0, "", ""
                ),
                "env DEBIAN_FRONTEND=noninteractive apt-get clean": CommandResult(
                    True, 0, "", ""
                ),
            },
        )
        result = runAptUpdates(
            host,
            RunConfig(dry_run=False),
            _say_collect([]),
        )
        self.assertEqual(result.outcome, ChapterOutcome.SUCCESS)
        all_argv = [" ".join(rec.argv) for rec in host.getCommandLog()]
        joined = " | ".join(all_argv)
        self.assertIn("dist-upgrade", joined)
        self.assertNotIn("--allow-downgrades", joined)
        self.assertIn("DEBIAN_FRONTEND=noninteractive", joined)


class TestPathHelpers(unittest.TestCase):
    def test_path_object_roundtrip(self) -> None:
        # Sanity: FakeHostRuntime keys are strings.
        host = FakeHostRuntime()
        self.assertFalse(host.pathExists(Path("/nope")))


if __name__ == "__main__":
    unittest.main()
