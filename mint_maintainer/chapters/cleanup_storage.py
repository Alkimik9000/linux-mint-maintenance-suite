"""Deep cleanup & storage chapters: 10 (Logs), 11 (Kernels), 14 (Docker), 15 (Locate DB), 16 (Deep clean), 17 (SSD)."""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Callable, List

from mint_maintainer.chapters._shared import ensureToolOrOptInInstall, runStep
from mint_maintainer.model import ChapterOutcome, ChapterResult, RunConfig
from mint_maintainer.runtime import HostRuntime


def _extractJournalSize(output: str) -> str:
    match = re.search(r"\d+(?:\.\d+)?[KMGT]", output, re.IGNORECASE)
    return match.group(0) if match else "unknown"


def runLogCleanup(
    host: HostRuntime, config: RunConfig, say: Callable[[str], None]
) -> ChapterResult:
    del config
    say("\n📚 Cleaning up system journal logs older than 2 weeks (cap 500M)...")
    if not host.commandExists("journalctl"):
        say("journalctl is not available on this host.")
        return ChapterResult(
            10, "logs", "Log Cleanup", ChapterOutcome.SKIPPED, "journalctl unavailable"
        )

    before_q = host.query("check journal disk usage", ["journalctl", "--disk-usage"])
    before_size: str = _extractJournalSize(before_q.stdout + "\n" + before_q.stderr)
    say("Current log storage: " + before_size)

    vac = runStep(
        host,
        say,
        "clean up old system logs (keep 2 weeks / 500M)",
        ["journalctl", "--vacuum-time=2weeks", "--vacuum-size=500M"],
    )
    if host.dry_run:
        return ChapterResult(
            10, "logs", "Log Cleanup", ChapterOutcome.SUCCESS, "Size " + before_size + " (dry-run)"
        )

    after_q = host.query("check journal disk usage after cleanup", ["journalctl", "--disk-usage"])
    after_size: str = _extractJournalSize(after_q.stdout + "\n" + after_q.stderr)
    say("Log storage after cleanup: " + after_size)
    return ChapterResult(
        10,
        "logs",
        "Log Cleanup",
        ChapterOutcome.SUCCESS if vac.success else ChapterOutcome.ATTENTION,
        ("Cleaned to " + after_size) if vac.success else "Log cleanup failed",
    )


def runKernelCleanup(
    host: HostRuntime, config: RunConfig, say: Callable[[str], None]
) -> ChapterResult:
    del config
    say("\n🖥️ Checking installed system kernels (keeping newest 2)...")
    if not host.commandExists("dpkg"):
        say("dpkg is not available on this host.")
        return ChapterResult(
            11, "kernels", "Kernel Cleanup", ChapterOutcome.SKIPPED, "Non-APT system"
        )

    uname_res = host.query("check running kernel", ["uname", "-r"])
    if uname_res.stdout.strip():
        say("Running kernel: " + uname_res.stdout.strip())

    dpkg_res = host.query("list installed kernel packages", ["dpkg", "-l"])
    kernel_count: int = sum(
        1
        for line in dpkg_res.stdout.splitlines()
        if re.match(r"^ii\s+linux-image-[0-9]\S*", line)
    )
    say("You currently have " + str(kernel_count) + " kernel(s) installed.")

    if host.commandExists("apt-mark"):
        holds = host.query("check held kernels", ["apt-mark", "showhold"])
        held_kernels = [
            ln.strip() for ln in holds.stdout.splitlines() if "linux-image" in ln
        ]
        if held_kernels:
            say("⚠️  These kernels are being held:")
            for kernel in held_kernels:
                say("   " + kernel)

    if kernel_count <= 2:
        say("✅ No kernel cleanup needed!")
        return ChapterResult(
            11,
            "kernels",
            "Kernel Cleanup",
            ChapterOutcome.SUCCESS,
            "Already clean (" + str(kernel_count) + " kernels)",
        )

    res = runStep(
        host,
        say,
        "remove old unused kernels",
        ["env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "autoremove", "--purge", "-y"],
    )
    ok: bool = res.success or host.dry_run
    return ChapterResult(
        11,
        "kernels",
        "Kernel Cleanup",
        ChapterOutcome.SUCCESS if ok else ChapterOutcome.ATTENTION,
        "Cleaned old kernels" if ok else "Kernel cleanup failed",
    )


def runDockerCleanup(
    host: HostRuntime, config: RunConfig, say: Callable[[str], None]
) -> ChapterResult:
    del config
    say("\n🐳 Checking Docker disk usage and safe cleanup targets...")
    if not host.commandExists("docker"):
        say("Docker is not installed.")
        return ChapterResult(
            14, "docker", "Docker Cleanup", ChapterOutcome.SUCCESS, "Not installed (optional)"
        )

    info = host.query("check Docker daemon", ["docker", "info"])
    if not info.success:
        say("Docker daemon is not running — skipping without starting the service.")
        return ChapterResult(
            14, "docker", "Docker Cleanup", ChapterOutcome.SKIPPED, "Daemon not running (skipped)"
        )

    df_res = host.query("check Docker disk usage", ["docker", "system", "df"])
    if df_res.stdout.strip():
        for line in df_res.stdout.splitlines():
            say("   " + line)

    ps_res = host.query(
        "count stopped Docker containers", ["docker", "ps", "-a", "-q", "-f", "status=exited"]
    )
    img_res = host.query(
        "count dangling Docker images", ["docker", "images", "-q", "-f", "dangling=true"]
    )
    stopped = [ln.strip() for ln in ps_res.stdout.splitlines() if ln.strip()]
    dangling = [ln.strip() for ln in img_res.stdout.splitlines() if ln.strip()]

    if not stopped and not dangling:
        say("✅ Docker is already clean!")
        return ChapterResult(
            14, "docker", "Docker Cleanup", ChapterOutcome.SUCCESS, "Docker already clean"
        )

    say(
        "\n⚠️  Found "
        + str(len(stopped))
        + " stopped container(s) and "
        + str(len(dangling))
        + " dangling image(s)."
    )
    r1 = runStep(
        host,
        say,
        "remove stopped containers older than 24h",
        ["docker", "container", "prune", "-f", "--filter", "until=24h"],
    )
    r2 = runStep(host, say, "remove dangling Docker images", ["docker", "image", "prune", "-f"])
    r3 = runStep(
        host,
        say,
        "clean Docker build cache older than 7 days",
        ["docker", "builder", "prune", "-f", "--filter", "until=168h"],
    )
    ok: bool = (r1.success and r2.success and r3.success) or host.dry_run
    return ChapterResult(
        14,
        "docker",
        "Docker Cleanup",
        ChapterOutcome.SUCCESS if ok else ChapterOutcome.ATTENTION,
        "Docker cleaned safely" if ok else "Docker cleanup failed",
    )


def runSearchDatabaseUpdate(
    host: HostRuntime, config: RunConfig, say: Callable[[str], None]
) -> ChapterResult:
    say("\n🔍 Checking file search database (plocate / mlocate)...")
    db_candidates: List[Path] = [
        Path("/var/lib/plocate/plocate.db"),
        Path("/var/lib/mlocate/mlocate.db"),
    ]
    for db_path in db_candidates:
        if host.pathExists(db_path):
            mtime = host.fileMtimeEpoch(db_path)
            if mtime is not None:
                age_sec: float = time.time() - mtime
                if 0 <= age_sec < 24 * 3600:
                    hours: int = int(age_sec // 3600)
                    say(
                        "✅ Database ("
                        + str(db_path)
                        + ") was updated "
                        + str(hours)
                        + " hours ago. Still fresh!"
                    )
                    return ChapterResult(
                        15, "locate-db", "Search Database", ChapterOutcome.SUCCESS, "Already up to date"
                    )
            break

    has_updatedb = ensureToolOrOptInInstall(
        host,
        config,
        say,
        tool="updatedb",
        package="plocate",
        description="install plocate search index tool",
    )
    if not has_updatedb:
        say("updatedb is not installed (install with: sudo apt install plocate).")
        return ChapterResult(
            15,
            "locate-db",
            "Search Database",
            ChapterOutcome.SKIPPED,
            "plocate/updatedb not installed",
        )

    upd = runStep(host, say, "refresh file search database", ["updatedb"])
    ok: bool = upd.success or host.dry_run
    return ChapterResult(
        15,
        "locate-db",
        "Search Database",
        ChapterOutcome.SUCCESS if ok else ChapterOutcome.ATTENTION,
        "Database refreshed" if ok else "Search DB update failed",
    )


def runDeepClean(
    host: HostRuntime, config: RunConfig, say: Callable[[str], None]
) -> ChapterResult:
    del config
    say("\n🧹 Checking BleachBit for user cache and temporary file cleanup...")
    if not host.commandExists("bleachbit"):
        say("BleachBit is not installed.")
        return ChapterResult(
            16, "deep-clean", "Deep Clean", ChapterOutcome.SUCCESS, "Not installed (optional)"
        )

    cleaners = host.query(
        "list BleachBit cleaners", ["bleachbit", "--list-cleaners"], as_user=True
    )
    lines = [ln.strip() for ln in cleaners.stdout.splitlines() if ln.strip()]
    if lines:
        say("Available cleaners (sample):")
        for line in lines[:10]:
            say("   " + line)

    res = runStep(
        host,
        say,
        "clean user cache and temp files",
        ["bleachbit", "--clean", "system.cache", "system.tmp"],
        as_user=True,
    )
    ok: bool = res.success or host.dry_run
    return ChapterResult(
        16,
        "deep-clean",
        "Deep Clean",
        ChapterOutcome.SUCCESS if ok else ChapterOutcome.ATTENTION,
        "Deep cleaned" if ok else "BleachBit clean failed",
    )


def runSsdOptimization(
    host: HostRuntime, config: RunConfig, say: Callable[[str], None]
) -> ChapterResult:
    del config
    say("\n⚡ Running periodic SSD TRIM optimization...")
    if not host.commandExists("fstrim"):
        say("fstrim is not available on this host.")
        return ChapterResult(
            17, "ssd", "SSD Optimization", ChapterOutcome.SKIPPED, "fstrim unavailable"
        )

    res = runStep(host, say, "optimize SSD drives", ["fstrim", "-av"])
    ok: bool = res.success or host.dry_run
    return ChapterResult(
        17,
        "ssd",
        "SSD Optimization",
        ChapterOutcome.SUCCESS if ok else ChapterOutcome.ATTENTION,
        "SSDs optimized" if ok else "SSD trim failed",
    )
