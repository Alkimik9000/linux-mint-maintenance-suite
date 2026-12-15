"""Storage, systemd & GPU diagnostic chapters: 12 (Disk health), 18 (System health), 19 (GPU)."""

from __future__ import annotations

import re
from typing import Callable, List, Optional, Tuple

from mint_maintainer.chapters._shared import ensureToolOrOptInInstall
from mint_maintainer.model import ChapterOutcome, ChapterResult, RunConfig
from mint_maintainer.runtime import HostRuntime

_IGNORED_BLOCK_PREFIXES: Tuple[str, ...] = ("zram", "loop", "ram")


def runDiskHealthCheck(
    host: HostRuntime, config: RunConfig, say: Callable[[str], None]
) -> ChapterResult:
    say("\n💾 Let me check if your physical storage drives report healthy SMART status...")
    has_smartctl = ensureToolOrOptInInstall(
        host,
        config,
        say,
        tool="smartctl",
        package="smartmontools",
        description="install disk health monitoring tools",
    )
    if not has_smartctl:
        say("smartctl is not installed (install with: sudo apt install smartmontools).")
        return ChapterResult(
            12,
            "disk-health",
            "Disk Health",
            ChapterOutcome.SKIPPED,
            "smartmontools not installed",
        )

    blk = host.query("list block disk devices", ["lsblk", "-ndo", "TYPE,NAME"])
    disks: List[str] = []
    for line in blk.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] == "disk" and not parts[1].startswith(_IGNORED_BLOCK_PREFIXES):
            disks.append(parts[1])

    if not disks:
        say("No physical disk devices found to inspect.")
        return ChapterResult(
            12, "disk-health", "Disk Health", ChapterOutcome.SKIPPED, "No physical disks detected"
        )

    say("\nChecking " + str(len(disks)) + " storage device(s)...")
    all_healthy: bool = True
    for disk in disks:
        say("\n📊 Checking /dev/" + disk + "...")
        res = host.query("check SMART health /dev/" + disk, ["smartctl", "-H", "/dev/" + disk], as_root=True)
        combined: str = res.stdout + "\n" + res.stderr
        healthy: bool = (
            "passed" in combined.lower()
            or bool(re.search(r"smart health status:\s*ok", combined, re.IGNORECASE))
        )
        if healthy:
            say("   ✅ Healthy!")
        else:
            say("⚠️     Drive /dev/" + disk + " may have issues! Consider backing up important data.")
            all_healthy = False

    return ChapterResult(
        12,
        "disk-health",
        "Disk Health",
        ChapterOutcome.SUCCESS if all_healthy else ChapterOutcome.ATTENTION,
        ("All " + str(len(disks)) + " drive(s) healthy") if all_healthy else "Drive issues detected!",
    )


def runSystemHealthCheck(
    host: HostRuntime, config: RunConfig, say: Callable[[str], None]
) -> ChapterResult:
    del config
    say("\n🏥 Let me run a quick health check on system services and recent logs...")
    if not host.commandExists("systemctl"):
        say("systemctl is not available on this host.")
        return ChapterResult(
            18, "system-health", "System Health", ChapterOutcome.SKIPPED, "systemctl unavailable"
        )

    failed = host.query(
        "check failed systemd units",
        ["systemctl", "--failed", "--no-pager", "--no-legend"],
    )
    unit_lines: List[str] = [
        ln.strip()
        for ln in failed.stdout.splitlines()
        if ln.strip() and not ln.strip().lower().startswith("0 loaded units")
    ]
    if unit_lines:
        say("⚠️  Found some failed system services:")
        for line in unit_lines:
            say("   " + line)
    else:
        say("✅ All system services are running properly!")

    if host.commandExists("journalctl"):
        say("\n📊 Checking system logs for critical issues...")
        crit = host.query(
            "check recent critical log entries",
            ["journalctl", "-p", "3", "-xb", "--no-pager"],
        )
        entries = [
            ln
            for ln in crit.stdout.splitlines()
            if ln.strip() and not ln.strip().startswith("--")
        ]
        if entries:
            say("Found some recent critical log entries:")
            for line in entries[-5:]:
                say("   " + line)
        else:
            say("✅ No critical errors in recent logs!")

    if unit_lines:
        return ChapterResult(
            18,
            "system-health",
            "System Health",
            ChapterOutcome.ATTENTION,
            str(len(unit_lines)) + " failed service(s)",
        )
    return ChapterResult(
        18, "system-health", "System Health", ChapterOutcome.SUCCESS, "All services healthy"
    )


def runGpuCheck(
    host: HostRuntime, config: RunConfig, say: Callable[[str], None]
) -> ChapterResult:
    del config
    say("\n🎮 Checking graphics card status...")

    if host.commandExists("nvidia-smi"):
        gpu = host.query(
            "query NVIDIA GPU status",
            [
                "nvidia-smi",
                "--query-gpu=driver_version,name,memory.total,temperature.gpu",
                "--format=csv,noheader",
            ],
        )
        parsed: List[Tuple[str, str, str, float]] = []
        for line in gpu.stdout.splitlines():
            if not line.strip():
                continue
            parts = [p.strip() for p in line.split(",", 3)]
            if len(parts) != 4:
                continue
            temp_match = re.match(r"(-?\d+(?:\.\d+)?)", parts[3])
            if not temp_match:
                continue
            parsed.append((parts[0], parts[1], parts[2], float(temp_match.group(1))))

        if not gpu.success or not parsed:
            say("⚠️  Could not read NVIDIA GPU information.")
            return ChapterResult(
                19, "gpu", "Graphics Card", ChapterOutcome.ATTENTION, "GPU detection issue"
            )

        max_temp: Optional[float] = None
        first_driver: str = parsed[0][0]
        for driver, name, mem, temp in parsed:
            say("✅ Graphics card detected!")
            say("   • Card: " + name)
            say("   • Driver: " + driver)
            say("   • Memory: " + mem)
            say("   • Temperature: " + str(int(temp)) + "°C")
            max_temp = temp if max_temp is None else max(max_temp, temp)

        if max_temp is not None and max_temp > 80.0:
            say("⚠️  Your GPU is running hot! Check fan dust or case airflow.")
            return ChapterResult(
                19,
                "gpu",
                "Graphics Card",
                ChapterOutcome.ATTENTION,
                "GPU hot (" + str(int(max_temp)) + "°C), driver " + first_driver,
            )
        return ChapterResult(
            19,
            "gpu",
            "Graphics Card",
            ChapterOutcome.SUCCESS,
            "GPU healthy, driver " + first_driver,
        )

    if host.commandExists("lspci"):
        pci = host.query("detect PCI graphics adapters", ["lspci"])
        adapters = [
            ln.strip()
            for ln in pci.stdout.splitlines()
            if any(tok in ln.lower() for tok in ("vga", "3d controller", "display controller"))
        ]
        for adapter in adapters:
            say("   • Adapter: " + adapter)
        if any("nvidia" in adapter.lower() for adapter in adapters):
            say("⚠️  NVIDIA adapter detected, but nvidia-smi is missing.")
            return ChapterResult(
                19,
                "gpu",
                "Graphics Card",
                ChapterOutcome.ATTENTION,
                "NVIDIA GPU without nvidia-smi",
            )

    say("No NVIDIA GPU detected (skipping NVIDIA driver telemetry).")
    return ChapterResult(
        19, "gpu", "Graphics Card", ChapterOutcome.SKIPPED, "Skipped (no NVIDIA GPU)"
    )
