"""PipelineRunner: execute registered chapters against a HostRuntime."""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path
from typing import List, Optional, TextIO

from mint_maintainer.model import (
    ChapterOutcome,
    ChapterResult,
    ChapterSpec,
    RunConfig,
    RunMetrics,
)
from mint_maintainer.registry import filterSpecs, getChapterSpecs, getHandlerMap
from mint_maintainer.report import ReportRenderer
from mint_maintainer.runtime import HostRuntime
from mint_maintainer.utils import detectDesktopLabel, detectOsLabel, resolveReportDir


def buildSystemLabel(host: HostRuntime) -> str:
    os_path: Path = Path("/etc/os-release")
    if host.pathExists(os_path):
        try:
            return detectOsLabel(host.readText(os_path))
        except Exception:
            pass
    queried = host.query("read os-release", ["cat", "/etc/os-release"])
    if queried.success and queried.stdout.strip():
        return detectOsLabel(queried.stdout)
    return "Linux"


def buildDesktopLabel(host: HostRuntime) -> str:
    return detectDesktopLabel(host.getEnviron())


def runPipeline(
    host: HostRuntime,
    config: RunConfig,
    *,
    sink: Optional[TextIO] = None,
    now: Optional[datetime] = None,
) -> List[ChapterResult]:
    """
    Run the maintenance pipeline.

    Returns per-chapter results (chapters 1–20 that were selected).
    Chapter 21 summary is rendered into the report text, not returned
    as a handler result.
    """
    if sink is None:
        sink = sys.stdout

    specs: List[ChapterSpec] = getChapterSpecs()
    selected: List[ChapterSpec] = filterSpecs(specs, config)
    handlers = getHandlerMap()

    report_dir: Optional[Path] = resolveReportDir(
        config.report_dir,
        config.dry_run,
        config.save_report,
    )
    report_path: Optional[str] = None
    if report_dir is not None:
        report_dir.mkdir(parents=True, exist_ok=True)
        stamp: datetime = now or datetime.now()
        report_path = str(
            report_dir
            / (
                "system-maintenance-report-"
                + stamp.strftime("%Y%m%d-%H%M%S")
                + ".txt"
            )
        )

    renderer = ReportRenderer(sink=sink, report_path=report_path)
    system_label: str = buildSystemLabel(host)
    desktop_label: str = buildDesktopLabel(host)

    renderer.writeWelcome(
        # Welcome TOC always shows the full 21-chapter map.
        [spec for spec in specs],
        dry_run=config.dry_run,
        system_label=system_label,
        desktop_label=desktop_label,
        report_path=report_path,
        now=now,
    )

    initial_free: int = host.diskFreeBytes("/")
    results: List[ChapterResult] = []

    for spec in selected:
        renderer.chapterHeader(spec.num, spec.title)
        handler = handlers[spec.num]
        result: ChapterResult = handler(host, config, renderer.say)
        results.append(result)

    final_free: int = host.diskFreeBytes("/")
    metrics = RunMetrics(
        initial_free_bytes=initial_free,
        final_free_bytes=final_free,
        reboot_required=host.rebootRequired(),
        system_label=system_label,
        desktop_label=desktop_label,
    )

    renderer.chapterHeader(21, "Final Summary")
    renderer.writeSummary(results, metrics, report_path)

    if report_path:
        renderer.persist(report_path)

    # Ensure attention outcomes are visible even when all deferred.
    _ = ChapterOutcome
    return results
