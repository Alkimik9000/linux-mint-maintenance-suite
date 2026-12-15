"""Pure report rendering: ChapterResult list + RunMetrics -> text."""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional, TextIO

from mint_maintainer.model import ChapterOutcome, ChapterResult, ChapterSpec, RunMetrics
from mint_maintainer.utils import (
    CH_WIDTH,
    STATUS_ATTENTION,
    STATUS_COMPLETE,
    STATUS_DEFERRED,
    STATUS_SKIPPED,
    STATUS_SUCCESS,
    formatBytesAsMb,
    wrapText,
)


def outcomeToStatus(outcome: ChapterOutcome) -> str:
    if outcome == ChapterOutcome.SUCCESS:
        return STATUS_SUCCESS
    if outcome == ChapterOutcome.ATTENTION:
        return STATUS_ATTENTION
    if outcome == ChapterOutcome.SKIPPED:
        return STATUS_SKIPPED
    if outcome == ChapterOutcome.DEFERRED:
        return STATUS_DEFERRED
    return STATUS_ATTENTION


class ReportRenderer:
    """Formats live narration and the final summary table."""

    def __init__(
        self,
        sink: Optional[TextIO] = None,
        report_path: Optional[str] = None,
    ) -> None:
        self._lines: List[str] = []
        self._sink: Optional[TextIO] = sink
        self.report_path: Optional[str] = report_path

    def say(self, text: str, *, is_error: bool = False) -> None:
        prefix: str = "⚠️  " if is_error else ""
        body: str = prefix + text
        for line in wrapText(body, CH_WIDTH):
            self._lines.append(line)
            if self._sink is not None:
                self._sink.write(line + "\n")
                self._sink.flush()

    def chapterHeader(self, num: int, title: str) -> None:
        self.say("")
        self.say("# ------------------------------------------------------------")
        self.say("# Chapter " + str(num) + " — " + title)
        self.say("# ------------------------------------------------------------")
        self.say("")

    def writeWelcome(
        self,
        specs: List[ChapterSpec],
        *,
        dry_run: bool,
        system_label: str,
        desktop_label: str,
        report_path: Optional[str],
        now: Optional[datetime] = None,
    ) -> None:
        stamp: datetime = now or datetime.now()
        mode: str = (
            "Test Run (no changes will be made)"
            if dry_run
            else "Full Maintenance"
        )
        report_display: str = report_path or "(stdout only — no report file)"
        self.say("🖥️  SYSTEM MAINTENANCE REPORT")
        self.say("============================")
        self.say("")
        self.say("Hello! I'm your computer maintenance assistant.")
        self.say("Today is " + stamp.strftime("%A, %B %d, %Y at %I:%M %p"))
        self.say("")
        self.say("I'm going to help keep your computer running smoothly by:")
        self.say("• Installing security updates")
        self.say("• Cleaning up unnecessary files")
        self.say("• Checking your system's health")
        self.say("• Making sure everything is up-to-date")
        self.say("")
        self.say("Mode: " + mode)
        self.say("Your system: " + system_label + " with " + desktop_label)
        self.say("This report: " + report_display)
        self.say("")
        self.say("📑 What I'll Do Today:")
        self.say("----------------------")
        for spec in specs:
            self.say(str(spec.num) + ". " + spec.toc_label)
        self.say("")
        self.say("Let's begin! This usually takes 10-30 minutes.")
        self.say("")

    def writeSummary(
        self,
        results: List[ChapterResult],
        metrics: RunMetrics,
        report_path: Optional[str],
    ) -> None:
        self.say("")
        self.say("🎉 All done! Here's what happened today:")
        self.say("")

        header: str = (
            "%-30s | %-20s | %-30s"
            % ("Task", "Status", "Notes")
        )
        rule: str = (
            "%-30s | %-20s | %-30s"
            % (
                "-" * 30,
                "-" * 20,
                "-" * 30,
            )
        )
        self.say(header)
        self.say(rule)

        issues: int = 0
        for result in results:
            if result.num == 21:
                continue
            status: str = outcomeToStatus(result.outcome)
            if result.outcome == ChapterOutcome.ATTENTION:
                issues += 1
            row: str = (
                "%-30s | %-20s | %-30s"
                % (result.summary_label, status, result.notes)
            )
            self.say(row)

        delta_mb: int = formatBytesAsMb(
            metrics.final_free_bytes - metrics.initial_free_bytes
        )
        self.say("")
        self.say("📊 Space Summary:")
        if delta_mb > 0:
            self.say(
                "   🎉 Freed up approximately " + str(delta_mb) + "MB!"
            )
        elif delta_mb < -100:
            self.say(
                "   📈 Used "
                + str(abs(delta_mb))
                + "MB (updates need space)"
            )
        else:
            self.say("   ↔️ Disk space remained about the same")

        available_mb: int = formatBytesAsMb(metrics.final_free_bytes)
        self.say("   Available space: ~" + str(available_mb) + "MB")

        self.say("")
        self.say("📋 Overall Assessment:")
        if issues == 0:
            self.say("   🌟 Your system is in excellent shape!")
            self.say("   All maintenance tasks completed successfully.")
        elif issues <= 3:
            self.say("   👍 Your system is in good shape overall.")
            self.say(
                "   A few minor items need attention when convenient."
            )
        else:
            self.say("   ⚠️ Several items need your attention.")
            self.say("   Review the orange items above for details.")

        if metrics.reboot_required:
            self.say("")
            self.say("🔄 IMPORTANT: A restart is required!")
            self.say("   Some updates (like kernel or firmware) need a")
            self.say("   restart to take effect. Please restart soon.")

        self.say("")
        self.say("💾 This report has been saved to:")
        self.say("   " + (report_path or "(not written — stdout only)"))
        self.say("")
        self.say("🗓️ When to run maintenance again:")
        self.say("   • Weekly: For best performance and security")
        self.say("   • Monthly: Minimum recommended frequency")
        self.say("   • After major system changes or if issues arise")
        self.say("")
        self.say("👋 Thank you for maintaining your system!")
        self.say("   Your computer appreciates the care!")

        # Chapter 21 status line for callers that append results.
        _ = STATUS_COMPLETE

    def getText(self) -> str:
        return "\n".join(self._lines) + ("\n" if self._lines else "")

    def persist(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(self.getText())
        self.report_path = path
