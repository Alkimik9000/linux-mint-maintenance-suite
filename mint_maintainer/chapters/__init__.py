"""Maintenance chapters grouped by pipeline stage."""

from mint_maintainer.chapters.cleanup_storage import (
    runDeepClean,
    runDockerCleanup,
    runKernelCleanup,
    runLogCleanup,
    runSearchDatabaseUpdate,
    runSsdOptimization,
)
from mint_maintainer.chapters.ecosystems import (
    runFirmwareUpdates,
    runFlatpakUpdates,
    runGnomeExtensions,
    runHomebrewUpdates,
    runPythonToolsUpdates,
    runSnapUpdates,
    runStandaloneAppsCheck,
)
from mint_maintainer.chapters.health_security import (
    runDiskHealthCheck,
    runGpuCheck,
    runSystemHealthCheck,
)
from mint_maintainer.chapters.safety_core import (
    runAptUpdates,
    runAutoUpdatesCheck,
    runPackageSanity,
    runTimeshiftCheckpoint,
)

__all__ = [
    "runTimeshiftCheckpoint",
    "runHomebrewUpdates",
    "runAptUpdates",
    "runPackageSanity",
    "runFlatpakUpdates",
    "runSnapUpdates",
    "runPythonToolsUpdates",
    "runStandaloneAppsCheck",
    "runFirmwareUpdates",
    "runLogCleanup",
    "runKernelCleanup",
    "runDiskHealthCheck",
    "runGnomeExtensions",
    "runDockerCleanup",
    "runSearchDatabaseUpdate",
    "runDeepClean",
    "runSsdOptimization",
    "runSystemHealthCheck",
    "runGpuCheck",
    "runAutoUpdatesCheck",
]
