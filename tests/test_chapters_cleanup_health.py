"""Behavioral tests for Cleanup, Storage & Health chapters (Ch 10–12, 14–19)."""

from __future__ import annotations

import time
import unittest
from typing import List

from mint_maintainer.chapters import (
    runDeepClean,
    runDiskHealthCheck,
    runDockerCleanup,
    runGpuCheck,
    runKernelCleanup,
    runLogCleanup,
    runSearchDatabaseUpdate,
    runSsdOptimization,
    runSystemHealthCheck,
)
from mint_maintainer.model import ChapterOutcome, RunConfig
from mint_maintainer.runtime import CommandResult, FakeHostRuntime


def _say_collect(bucket: List[str]):
    def say(msg: str) -> None:
        bucket.append(msg)

    return say


class TestCleanupStorageChapters(unittest.TestCase):
    def test_log_cleanup_parses_size_and_vacuums(self) -> None:
        host = FakeHostRuntime(
            dry_run=False,
            existing_commands={"journalctl": True},
            query_responses={
                "journalctl --disk-usage": CommandResult(
                    True, 0, "Archived and active journals take up 312.4M in the file system.\n", ""
                )
            },
        )
        res = runLogCleanup(host, RunConfig(), _say_collect([]))
        self.assertEqual(res.outcome, ChapterOutcome.SUCCESS)
        self.assertEqual(res.notes, "Cleaned to 312.4M")
        root_cmds = [" ".join(r.argv) for r in host.getCommandLog() if r.kind == "exec_root"]
        self.assertIn("journalctl --vacuum-time=2weeks --vacuum-size=500M", root_cmds)

    def test_kernel_cleanup_uses_autoremove_never_byobu(self) -> None:
        dpkg_few = "ii  linux-image-6.8.0-44-generic  6.8  amd64\nii  linux-image-6.8.0-45-generic  6.8  amd64\n"
        host_clean = FakeHostRuntime(
            existing_commands={"dpkg": True},
            query_responses={"dpkg -l": CommandResult(True, 0, dpkg_few, "")},
        )
        res_clean = runKernelCleanup(host_clean, RunConfig(), _say_collect([]))
        self.assertEqual(res_clean.outcome, ChapterOutcome.SUCCESS)
        self.assertIn("2 kernels", res_clean.notes)

        dpkg_many = dpkg_few + "ii  linux-image-6.8.0-40-generic  6.8  amd64\n"
        host_many = FakeHostRuntime(
            dry_run=False,
            existing_commands={"dpkg": True, "apt-mark": True},
            query_responses={
                "dpkg -l": CommandResult(True, 0, dpkg_many, ""),
                "apt-mark showhold": CommandResult(True, 0, "", ""),
            },
        )
        res_many = runKernelCleanup(host_many, RunConfig(), _say_collect([]))
        self.assertEqual(res_many.outcome, ChapterOutcome.SUCCESS)
        all_cmds = " | ".join(" ".join(r.argv) for r in host_many.getCommandLog())
        self.assertIn("apt-get autoremove --purge -y", all_cmds)
        self.assertNotIn("byobu", all_cmds)
        self.assertNotIn("purge-old-kernels", all_cmds)

    def test_docker_stopped_daemon_never_starts_systemctl(self) -> None:
        host_stopped = FakeHostRuntime(
            dry_run=False,
            existing_commands={"docker": True},
            query_responses={
                "docker info": CommandResult(False, 1, "", "Cannot connect to Docker daemon")
            },
        )
        res_skip = runDockerCleanup(host_stopped, RunConfig(), _say_collect([]))
        self.assertEqual(res_skip.outcome, ChapterOutcome.SKIPPED)
        all_cmds = " | ".join(" ".join(r.argv) for r in host_stopped.getCommandLog())
        self.assertNotIn("systemctl", all_cmds)

        host_running = FakeHostRuntime(
            dry_run=False,
            existing_commands={"docker": True},
            query_responses={
                "docker info": CommandResult(True, 0, "Server Version: 27.0\n", ""),
                "docker ps -a -q -f status=exited": CommandResult(True, 0, "c1\n", ""),
                "docker images -q -f dangling=true": CommandResult(True, 0, "img1\n", ""),
            },
        )
        res_ok = runDockerCleanup(host_running, RunConfig(), _say_collect([]))
        self.assertEqual(res_ok.outcome, ChapterOutcome.SUCCESS)
        root_cmds = " | ".join(
            " ".join(r.argv) for r in host_running.getCommandLog() if r.kind == "exec_root"
        )
        self.assertIn("docker container prune -f --filter until=24h", root_cmds)
        self.assertIn("docker image prune -f", root_cmds)
        self.assertIn("docker builder prune -f --filter until=168h", root_cmds)

    def test_search_database_plocate_fresh_vs_stale_and_missing(self) -> None:
        now = time.time()
        plocate_db = "/var/lib/plocate/plocate.db"
        host_fresh = FakeHostRuntime(
            existing_commands={"updatedb": True},
            path_contents={plocate_db: ""},
            file_mtimes={plocate_db: now - 3600},
        )
        res_fresh = runSearchDatabaseUpdate(host_fresh, RunConfig(), _say_collect([]))
        self.assertEqual(res_fresh.outcome, ChapterOutcome.SUCCESS)
        self.assertEqual(res_fresh.notes, "Already up to date")
        self.assertEqual([r for r in host_fresh.getCommandLog() if r.kind == "exec_root"], [])

        host_stale = FakeHostRuntime(
            dry_run=False,
            existing_commands={"updatedb": True},
            path_contents={plocate_db: ""},
            file_mtimes={plocate_db: now - 48 * 3600},
        )
        res_stale = runSearchDatabaseUpdate(host_stale, RunConfig(), _say_collect([]))
        self.assertEqual(res_stale.outcome, ChapterOutcome.SUCCESS)
        self.assertEqual(res_stale.notes, "Database refreshed")
        self.assertIn(["updatedb"], [r.argv for r in host_stale.getCommandLog() if r.kind == "exec_root"])

        res_missing = runSearchDatabaseUpdate(FakeHostRuntime(), RunConfig(), _say_collect([]))
        self.assertEqual(res_missing.outcome, ChapterOutcome.SKIPPED)

    def test_deep_clean_and_ssd_trim(self) -> None:
        host_bb = FakeHostRuntime(
            dry_run=False,
            existing_commands={"bleachbit": True},
            query_responses={"bleachbit --list-cleaners": CommandResult(True, 0, "system.cache\n", "")},
        )
        res_bb = runDeepClean(host_bb, RunConfig(), _say_collect([]))
        self.assertEqual(res_bb.outcome, ChapterOutcome.SUCCESS)
        user_cmds = [r.argv for r in host_bb.getCommandLog() if r.kind == "exec_user"]
        self.assertIn(["bleachbit", "--clean", "system.cache", "system.tmp"], user_cmds)

        host_ssd = FakeHostRuntime(dry_run=False, existing_commands={"fstrim": True})
        res_ssd = runSsdOptimization(host_ssd, RunConfig(), _say_collect([]))
        self.assertEqual(res_ssd.outcome, ChapterOutcome.SUCCESS)
        self.assertIn(
            ["fstrim", "-av"],
            [r.argv for r in host_ssd.getCommandLog() if r.kind == "exec_root"],
        )


class TestHealthDiagnosticChapters(unittest.TestCase):
    def test_disk_health_skips_zram_supports_nvme_and_flags_failure(self) -> None:
        self.assertEqual(
            runDiskHealthCheck(FakeHostRuntime(), RunConfig(), _say_collect([])).outcome,
            ChapterOutcome.SKIPPED,
        )

        host_ok = FakeHostRuntime(
            existing_commands={"smartctl": True},
            query_responses={
                "lsblk -ndo TYPE,NAME": CommandResult(
                    True, 0, "disk zram0\ndisk sda\ndisk nvme0n1\n", ""
                ),
                "smartctl -H /dev/sda": CommandResult(
                    True, 0, "SMART overall-health self-assessment test result: PASSED\n", ""
                ),
                "smartctl -H /dev/nvme0n1": CommandResult(
                    True, 0, "SMART Health Status: OK\n", ""
                ),
            },
        )
        res_ok = runDiskHealthCheck(host_ok, RunConfig(), _say_collect([]))
        self.assertEqual(res_ok.outcome, ChapterOutcome.SUCCESS)
        self.assertEqual(res_ok.notes, "All 2 drive(s) healthy")
        queried = " ".join(" ".join(r.argv) for r in host_ok.getCommandLog())
        self.assertNotIn("zram0", queried)

        host_fail = FakeHostRuntime(
            existing_commands={"smartctl": True},
            query_responses={
                "lsblk -ndo TYPE,NAME": CommandResult(True, 0, "disk sda\n", ""),
                "smartctl -H /dev/sda": CommandResult(False, 4, "FAILED!\n", ""),
            },
        )
        res_fail = runDiskHealthCheck(host_fail, RunConfig(), _say_collect([]))
        self.assertEqual(res_fail.outcome, ChapterOutcome.ATTENTION)

    def test_system_health_healthy_vs_failed_units(self) -> None:
        host_ok = FakeHostRuntime(
            existing_commands={"systemctl": True, "journalctl": True},
            query_responses={
                "systemctl --failed": CommandResult(True, 0, "", ""),
                "journalctl -p 3": CommandResult(True, 0, "-- No entries --\n", ""),
            },
        )
        self.assertEqual(
            runSystemHealthCheck(host_ok, RunConfig(), _say_collect([])).outcome,
            ChapterOutcome.SUCCESS,
        )

        host_bad = FakeHostRuntime(
            existing_commands={"systemctl": True},
            query_responses={
                "systemctl --failed": CommandResult(
                    True, 0, "foo.service loaded failed failed Foo\n", ""
                )
            },
        )
        res_bad = runSystemHealthCheck(host_bad, RunConfig(), _say_collect([]))
        self.assertEqual(res_bad.outcome, ChapterOutcome.ATTENTION)
        self.assertEqual(res_bad.notes, "1 failed service(s)")

    def test_gpu_check_nvidia_healthy_hot_intel_and_missing_driver(self) -> None:
        host_cool = FakeHostRuntime(
            existing_commands={"nvidia-smi": True},
            query_responses={
                "nvidia-smi": CommandResult(
                    True, 0, "550.100, NVIDIA GeForce RTX 4070, 12288 MiB, 52\n", ""
                )
            },
        )
        res_cool = runGpuCheck(host_cool, RunConfig(), _say_collect([]))
        self.assertEqual(res_cool.outcome, ChapterOutcome.SUCCESS)
        self.assertEqual(res_cool.notes, "GPU healthy, driver 550.100")

        host_hot = FakeHostRuntime(
            existing_commands={"nvidia-smi": True},
            query_responses={
                "nvidia-smi": CommandResult(
                    True, 0, "550.100, NVIDIA GeForce RTX 4070, 12288 MiB, 87\n", ""
                )
            },
        )
        res_hot = runGpuCheck(host_hot, RunConfig(), _say_collect([]))
        self.assertEqual(res_hot.outcome, ChapterOutcome.ATTENTION)
        self.assertIn("87°C", res_hot.notes)

        host_intel = FakeHostRuntime(
            existing_commands={"lspci": True},
            query_responses={
                "lspci": CommandResult(
                    True, 0, "00:02.0 VGA compatible controller: Intel UHD Graphics\n", ""
                )
            },
        )
        res_intel = runGpuCheck(host_intel, RunConfig(), _say_collect([]))
        self.assertEqual(res_intel.outcome, ChapterOutcome.SKIPPED)

        host_nv_nodrv = FakeHostRuntime(
            existing_commands={"lspci": True},
            query_responses={
                "lspci": CommandResult(
                    True, 0, "01:00.0 VGA compatible controller: NVIDIA Corporation GP104\n", ""
                )
            },
        )
        res_nodrv = runGpuCheck(host_nv_nodrv, RunConfig(), _say_collect([]))
        self.assertEqual(res_nodrv.outcome, ChapterOutcome.ATTENTION)


if __name__ == "__main__":
    unittest.main()
