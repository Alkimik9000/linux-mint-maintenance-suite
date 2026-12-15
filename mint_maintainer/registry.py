"""Single-source CHAPTERS registry (TOC / order / summary labels)."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from mint_maintainer.chapters import (
    runAptUpdates,
    runAutoUpdatesCheck,
    runDeepClean,
    runDiskHealthCheck,
    runDockerCleanup,
    runFirmwareUpdates,
    runFlatpakUpdates,
    runGnomeExtensions,
    runGpuCheck,
    runHomebrewUpdates,
    runKernelCleanup,
    runLogCleanup,
    runPackageSanity,
    runPythonToolsUpdates,
    runSearchDatabaseUpdate,
    runSnapUpdates,
    runSsdOptimization,
    runStandaloneAppsCheck,
    runSystemHealthCheck,
    runTimeshiftCheckpoint,
)
from mint_maintainer.model import ChapterHandler, ChapterSpec, RunConfig

# (num, slug, title, toc_label, summary_label, required_tool, on_missing)
_CHAPTER_ROWS: List[Tuple[int, str, str, str, str, Optional[str], str]] = [
    (
        1,
        "timeshift",
        "Creating a Safety Checkpoint",
        "Create a Safety Checkpoint",
        "Safety Checkpoint",
        "timeshift",
        "attention",
    ),
    (
        2,
        "homebrew",
        "Updating Command-Line Tools (Homebrew)",
        "Update Command-Line Tools (Homebrew)",
        "Homebrew Tools",
        "brew",
        "optional",
    ),
    (
        3,
        "apt",
        "Updating Your Core System Software",
        "Update System Software (APT)",
        "System Updates",
        None,
        "skip",
    ),
    (
        4,
        "package-sanity",
        "Checking for Package Issues",
        "Check for Package Issues",
        "Package Cleanup",
        None,
        "skip",
    ),
    (
        5,
        "flatpak",
        "Updating Desktop Applications (Flatpak)",
        "Update Desktop Applications (Flatpak)",
        "Flatpak Apps",
        "flatpak",
        "optional",
    ),
    (
        6,
        "snap",
        "Updating Snap Applications",
        "Update Snap Applications",
        "Snap Apps",
        "snap",
        "optional",
    ),
    (
        7,
        "python",
        "Updating Python Tools",
        "Update Python Tools",
        "Python Tools",
        "pipx",
        "optional",
    ),
    (
        8,
        "standalone",
        "Checking Standalone Applications",
        "Check Standalone Applications",
        "AppImage Check",
        None,
        "skip",
    ),
    (
        9,
        "firmware",
        "Updating Device Firmware",
        "Update Device Firmware",
        "Firmware Updates",
        "fwupdmgr",
        "optional",
    ),
    (
        10,
        "logs",
        "Cleaning Up Old Log Files",
        "Clean Up Old Log Files",
        "Log Cleanup",
        "journalctl",
        "skip",
    ),
    (
        11,
        "kernels",
        "Removing Old System Kernels",
        "Remove Old System Kernels",
        "Kernel Cleanup",
        None,
        "skip",
    ),
    (
        12,
        "disk-health",
        "Checking Hard Drive Health",
        "Check Hard Drive Health",
        "Disk Health",
        "smartctl",
        "optional",
    ),
    (
        13,
        "gnome-extensions",
        "Updating Desktop Extensions",
        "Update Desktop Extensions",
        "GNOME Extensions",
        "gnome-extensions",
        "optional",
    ),
    (
        14,
        "docker",
        "Cleaning Up Docker Containers",
        "Clean Up Docker Containers",
        "Docker Cleanup",
        "docker",
        "optional",
    ),
    (
        15,
        "locate-db",
        "Refreshing File Search Database",
        "Refresh File Search Database",
        "Search Database",
        None,
        "optional",
    ),
    (
        16,
        "deep-clean",
        "Deep Cleaning Temporary Files",
        "Deep Clean Temporary Files",
        "Deep Clean",
        "bleachbit",
        "optional",
    ),
    (
        17,
        "ssd",
        "Optimizing SSD Performance",
        "Optimize SSD Performance",
        "SSD Optimization",
        "fstrim",
        "optional",
    ),
    (
        18,
        "system-health",
        "Checking System Health",
        "Check System Health",
        "System Health",
        "systemctl",
        "skip",
    ),
    (
        19,
        "gpu",
        "Checking Graphics Card",
        "Check Graphics Card",
        "Graphics Card",
        None,
        "optional",
    ),
    (
        20,
        "auto-updates",
        "Verifying Automatic Updates",
        "Verify Automatic Updates",
        "Auto Updates",
        None,
        "skip",
    ),
    (
        21,
        "summary",
        "Final Summary",
        "Final Summary",
        "Final Summary",
        None,
        "skip",
    ),
]


def getChapterSpecs() -> List[ChapterSpec]:
    specs: List[ChapterSpec] = []
    for row in _CHAPTER_ROWS:
        specs.append(
            ChapterSpec(
                num=row[0],
                slug=row[1],
                title=row[2],
                toc_label=row[3],
                summary_label=row[4],
                required_tool=row[5],
                on_missing=row[6],
            )
        )
    return specs


def getHandlerMap() -> Dict[int, ChapterHandler]:
    return {
        1: runTimeshiftCheckpoint,
        2: runHomebrewUpdates,
        3: runAptUpdates,
        4: runPackageSanity,
        5: runFlatpakUpdates,
        6: runSnapUpdates,
        7: runPythonToolsUpdates,
        8: runStandaloneAppsCheck,
        9: runFirmwareUpdates,
        10: runLogCleanup,
        11: runKernelCleanup,
        12: runDiskHealthCheck,
        13: runGnomeExtensions,
        14: runDockerCleanup,
        15: runSearchDatabaseUpdate,
        16: runDeepClean,
        17: runSsdOptimization,
        18: runSystemHealthCheck,
        19: runGpuCheck,
        20: runAutoUpdatesCheck,
    }


def filterSpecs(
    specs: List[ChapterSpec],
    config: RunConfig,
) -> List[ChapterSpec]:
    selected: List[ChapterSpec] = []
    only: set[int] | None = (
        set(config.only_chapters) if config.only_chapters else None
    )
    skip: set[int] = set(config.skip_chapters or [])
    for spec in specs:
        if spec.num == 21:
            # Summary is rendered by the pipeline, not as a handler chapter.
            continue
        if only is not None and spec.num not in only:
            continue
        if spec.num in skip:
            continue
        selected.append(spec)
    return selected
