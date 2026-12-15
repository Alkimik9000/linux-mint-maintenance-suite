"""Chapter 1 — Timeshift safety checkpoint (root-safe JSON annotate)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from mint_maintainer.model import ChapterOutcome, ChapterResult, RunConfig
from mint_maintainer.runtime import HostRuntime
from mint_maintainer.utils import (
    buildMaintNote,
    hasMaintMarker,
    parseTimeshiftBackend,
    parseTimeshiftSnapshotLocation,
    prependComment,
    resolveDesktopUser,
)


def _findSnapshotRoot(
    host: HostRuntime,
    list_output: str,
) -> Optional[Path]:
    parsed: Optional[str] = parseTimeshiftSnapshotLocation(list_output)
    candidates: List[Path] = []
    if parsed:
        candidates.append(Path(parsed))
        # timeshift may report the timeshift root or the snapshots dir.
        if not str(parsed).endswith("timeshift"):
            candidates.append(Path(parsed) / "timeshift")

    username, _uid, _gid, _home = resolveDesktopUser()
    for base in (Path("/media") / username, Path("/mnt")):
        # Probe mount children when the runtime can list them.
        for name in host.listDirNames(base):
            candidates.append(base / name / "timeshift")

    candidates.append(Path("/timeshift"))

    for root in candidates:
        snapshots: Path = root / "snapshots"
        if host.pathExists(snapshots):
            return root
        # Accept root that IS the snapshots parent already named timeshift.
        if root.name == "snapshots" and host.pathExists(root):
            return root.parent
    return None


def _findLatestSnapshotWithInfo(
    host: HostRuntime,
    snapshots_dir: Path,
) -> Optional[Path]:
    names: List[str] = host.listDirNames(snapshots_dir)
    if not names:
        # Ask the host to list via root query when local listing is empty.
        listed = host.query(
            "list Timeshift snapshots",
            ["ls", "-1", str(snapshots_dir)],
            as_root=True,
        )
        names = [
            line.strip()
            for line in listed.stdout.splitlines()
            if line.strip()
        ]
        names = sorted(names, reverse=True)

    for name in names:
        candidate: Path = snapshots_dir / name
        info: Path = candidate / "info.json"
        if host.pathExists(info):
            return candidate
    return None


def runTimeshiftCheckpoint(
    host: HostRuntime,
    config: RunConfig,
    say: Callable[[str], None],
) -> ChapterResult:
    del config  # install_missing_tools intentionally unused (never auto-install)
    say(
        "\n📸 First, let me mark your current system state as a "
        "safe point to return to if needed."
    )
    say(
        "\nThink of this like saving your game before a boss fight - "
        "if anything goes wrong, we can restore everything back to "
        "exactly how it is right now."
    )

    if not host.commandExists("timeshift"):
        say(
            "⚠️  Timeshift isn't installed. This is your backup "
            "system - I highly recommend installing it!"
        )
        say("To install: sudo apt install timeshift")
        return ChapterResult(
            num=1,
            slug="timeshift",
            summary_label="Safety Checkpoint",
            outcome=ChapterOutcome.ATTENTION,
            notes="Timeshift not installed",
        )

    say("\n🔍 Checking your backup system...")
    say("Getting Timeshift configuration...")
    listed = host.query(
        "check Timeshift configuration",
        ["timeshift", "--list"],
        as_root=True,
    )
    list_output: str = listed.stdout or listed.stderr
    backend: str = parseTimeshiftBackend(list_output)
    say("Detected backend: " + backend)

    if backend == "BTRFS":
        say(
            "⚠️  You're using BTRFS backups. I can see your "
            "backups but can't add notes to them automatically. "
            "You can add notes manually in the Timeshift program."
        )
        return ChapterResult(
            num=1,
            slug="timeshift",
            summary_label="Safety Checkpoint",
            outcome=ChapterOutcome.ATTENTION,
            notes="BTRFS mode - manual notes only",
        )

    snapshot_root: Optional[Path] = _findSnapshotRoot(host, list_output)
    if snapshot_root is None:
        say("⚠️  Could not find Timeshift snapshot location!")
        say("Please ensure:")
        say("   • Timeshift is configured")
        say("   • Your backup drive is mounted")
        say("   • Snapshots exist")
        return ChapterResult(
            num=1,
            slug="timeshift",
            summary_label="Safety Checkpoint",
            outcome=ChapterOutcome.ATTENTION,
            notes="Cannot find snapshots",
        )

    snapshots_dir: Path = snapshot_root / "snapshots"
    say("Looking for snapshots in: " + str(snapshots_dir))
    latest: Optional[Path] = _findLatestSnapshotWithInfo(host, snapshots_dir)
    if latest is None:
        say("⚠️  No snapshots found! Please create one first.")
        say("You can create a snapshot using the Timeshift GUI.")
        return ChapterResult(
            num=1,
            slug="timeshift",
            summary_label="Safety Checkpoint",
            outcome=ChapterOutcome.ATTENTION,
            notes="No snapshots exist",
        )

    snapshot_name: str = latest.name
    say("\n✅ Found your latest complete backup: " + snapshot_name)
    info_json: Path = latest / "info.json"
    now: datetime = datetime.now()
    pretty_time: str = now.strftime("%I:%M %p")
    pretty_datetime: str = now.strftime("%B %d, %Y at %I:%M %p")
    note: str = buildMaintNote(now)

    try:
        existing_doc: Dict[str, Any] = host.readJson(info_json)
    except Exception:
        # Root-owned file may need a query read in live mode; Fake always has it.
        raw = host.query(
            "read snapshot info.json",
            ["cat", str(info_json)],
            as_root=True,
        )
        if not raw.success:
            say("⚠️  No info.json found in snapshot directory!")
            return ChapterResult(
                num=1,
                slug="timeshift",
                summary_label="Safety Checkpoint",
                outcome=ChapterOutcome.ATTENTION,
                notes="Missing info.json",
            )
        import json

        existing_doc = json.loads(raw.stdout)

    existing_comments: str = str(existing_doc.get("comments") or "")
    if hasMaintMarker(existing_comments):
        say("Checkpoint marker already present — leaving comments unchanged.")
        return ChapterResult(
            num=1,
            slug="timeshift",
            summary_label="Safety Checkpoint",
            outcome=ChapterOutcome.SUCCESS,
            notes="Checkpoint already marked",
        )

    def mutator(data: Dict[str, Any]) -> Dict[str, Any]:
        updated: Dict[str, Any] = dict(data)
        updated["comments"] = prependComment(
            str(data.get("comments") or "") or None,
            note,
        )
        return updated

    say("Adding maintenance note to snapshot...")
    result = host.mutateJsonRoot(
        "annotate Timeshift info.json",
        info_json,
        mutator,
    )
    if not result.success:
        say("⚠️  Failed to update info.json: " + result.stderr)
        return ChapterResult(
            num=1,
            slug="timeshift",
            summary_label="Safety Checkpoint",
            outcome=ChapterOutcome.ATTENTION,
            notes="Failed to update info.json",
        )

    if host.dry_run:
        say("(Test mode: Would add this note to snapshot)")
        for line in note.splitlines()[:10]:
            say("   " + line)
    else:
        say("✅ Successfully added maintenance checkpoint!")
        say("   The snapshot now shows:")
        say("   • When: " + pretty_datetime)
        say("   • Why: Pre-maintenance safety checkpoint")

    return ChapterResult(
        num=1,
        slug="timeshift",
        summary_label="Safety Checkpoint",
        outcome=ChapterOutcome.SUCCESS,
        notes="Checkpoint marked at " + pretty_time,
    )
