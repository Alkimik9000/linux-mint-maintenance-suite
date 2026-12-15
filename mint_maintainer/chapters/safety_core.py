"""Safety & core system chapters: 1 (Timeshift), 3 (APT), 4 (Package sanity), 20 (Auto-updates)."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from mint_maintainer.chapters._shared import runStep
from mint_maintainer.model import ChapterOutcome, ChapterResult, RunConfig
from mint_maintainer.runtime import HostRuntime
from mint_maintainer.utils import (
    buildMaintNote,
    formatBytesAsMb,
    hasMaintMarker,
    parseTimeshiftBackend,
    parseTimeshiftSnapshotLocation,
    prependComment,
)

_APT_ENV_PREFIX: List[str] = ["env", "DEBIAN_FRONTEND=noninteractive"]
_APT_OPTS: List[str] = [
    "-o",
    "Dpkg::Options::=--force-confdef",
    "-o",
    "Dpkg::Options::=--force-confold",
    "-o",
    "APT::Get::Always-Include-Phased-Updates=true",
]


def _findSnapshotRoot(host: HostRuntime, list_output: str) -> Optional[Path]:
    parsed: Optional[str] = parseTimeshiftSnapshotLocation(list_output)
    candidates: List[Path] = []
    if parsed:
        candidates.append(Path(parsed))
        if not str(parsed).endswith("timeshift"):
            candidates.append(Path(parsed) / "timeshift")

    username: str = host.desktopUserName()
    for base in (Path("/media") / username, Path("/mnt")):
        for name in host.listDirNames(base):
            candidates.append(base / name / "timeshift")
    candidates.append(Path("/timeshift"))

    for root in candidates:
        snapshots: Path = root / "snapshots"
        if host.pathExists(snapshots):
            return root
        if root.name == "snapshots" and host.pathExists(root):
            return root.parent
    return None


def _findLatestSnapshotWithInfo(host: HostRuntime, snapshots_dir: Path) -> Optional[Path]:
    names: List[str] = host.listDirNames(snapshots_dir)
    if not names:
        listed = host.query(
            "list Timeshift snapshots",
            ["ls", "-1", str(snapshots_dir)],
            as_root=True,
        )
        names = sorted(
            [line.strip() for line in listed.stdout.splitlines() if line.strip()],
            reverse=True,
        )

    for name in names:
        candidate: Path = snapshots_dir / name
        if host.pathExists(candidate / "info.json"):
            return candidate
    return None


def runTimeshiftCheckpoint(
    host: HostRuntime, config: RunConfig, say: Callable[[str], None]
) -> ChapterResult:
    del config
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
            1, "timeshift", "Safety Checkpoint", ChapterOutcome.ATTENTION, "Timeshift not installed"
        )

    say("\n🔍 Checking your backup system...")
    say("Getting Timeshift configuration...")
    listed = host.query("check Timeshift configuration", ["timeshift", "--list"], as_root=True)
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
            1,
            "timeshift",
            "Safety Checkpoint",
            ChapterOutcome.ATTENTION,
            "BTRFS mode - manual notes only",
        )

    snapshot_root: Optional[Path] = _findSnapshotRoot(host, list_output)
    if snapshot_root is None:
        say("⚠️  Could not find Timeshift snapshot location!")
        say("Please ensure:")
        say("   • Timeshift is configured")
        say("   • Your backup drive is mounted")
        say("   • Snapshots exist")
        return ChapterResult(
            1, "timeshift", "Safety Checkpoint", ChapterOutcome.ATTENTION, "Cannot find snapshots"
        )

    snapshots_dir: Path = snapshot_root / "snapshots"
    say("Looking for snapshots in: " + str(snapshots_dir))
    latest: Optional[Path] = _findLatestSnapshotWithInfo(host, snapshots_dir)
    if latest is None:
        say("⚠️  No snapshots found! Please create one first.")
        say("You can create a snapshot using the Timeshift GUI.")
        return ChapterResult(
            1, "timeshift", "Safety Checkpoint", ChapterOutcome.ATTENTION, "No snapshots exist"
        )

    say("\n✅ Found your latest complete backup: " + latest.name)
    info_json: Path = latest / "info.json"
    now: datetime = datetime.now()
    pretty_time: str = now.strftime("%I:%M %p")
    pretty_datetime: str = now.strftime("%B %d, %Y at %I:%M %p")
    note: str = buildMaintNote(now)

    try:
        existing_doc: Dict[str, Any] = host.readJson(info_json)
    except Exception:
        raw = host.query("read snapshot info.json", ["cat", str(info_json)], as_root=True)
        if not raw.success:
            say("⚠️  No info.json found in snapshot directory!")
            return ChapterResult(
                1, "timeshift", "Safety Checkpoint", ChapterOutcome.ATTENTION, "Missing info.json"
            )
        try:
            existing_doc = json.loads(raw.stdout)
        except json.JSONDecodeError:
            say("⚠️  Snapshot info.json could not be parsed.")
            return ChapterResult(
                1, "timeshift", "Safety Checkpoint", ChapterOutcome.ATTENTION, "Invalid info.json"
            )

    existing_comments: str = str(existing_doc.get("comments") or "")
    if hasMaintMarker(existing_comments):
        say("Checkpoint marker already present — leaving comments unchanged.")
        return ChapterResult(
            1, "timeshift", "Safety Checkpoint", ChapterOutcome.SUCCESS, "Checkpoint already marked"
        )

    def mutator(data: Dict[str, Any]) -> Dict[str, Any]:
        updated: Dict[str, Any] = dict(data)
        updated["comments"] = prependComment(str(data.get("comments") or "") or None, note)
        return updated

    say("Adding maintenance note to snapshot...")
    result = host.mutateJsonRoot("annotate Timeshift info.json", info_json, mutator)
    if not result.success:
        say("⚠️  Failed to update info.json: " + result.stderr)
        return ChapterResult(
            1,
            "timeshift",
            "Safety Checkpoint",
            ChapterOutcome.ATTENTION,
            "Failed to update info.json",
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
        1,
        "timeshift",
        "Safety Checkpoint",
        ChapterOutcome.SUCCESS,
        "Checkpoint marked at " + pretty_time,
    )


def runAptUpdates(
    host: HostRuntime, config: RunConfig, say: Callable[[str], None]
) -> ChapterResult:
    del config
    say(
        "\n📦 Now for the important part - updating your system's "
        "core software. This includes security fixes and bug repairs."
    )
    say(
        "\nThis is like getting oil changes for your car - it keeps "
        "everything running smoothly and safely."
    )

    free_before: int = host.diskFreeBytes("/")
    ok: bool = True

    update = runStep(
        host,
        say,
        "refresh the list of available updates",
        _APT_ENV_PREFIX + ["apt-get", "update"],
        fail_msg="apt-get update did not succeed.",
    )
    if not update.success and not host.dry_run:
        ok = False

    say("\n🔧 Let me make sure nothing is broken before we start...")
    if host.dry_run:
        say("   (Test mode: would run apt-get -f install if needed)")
    else:
        fix = host.execRoot(
            "fix broken packages",
            _APT_ENV_PREFIX + ["apt-get", "-f", "install", "-y"] + _APT_OPTS,
        )
        if fix.success and "0 upgraded" in (fix.stdout + fix.stderr):
            say("No broken packages detected.")
        elif fix.success:
            say("I fixed some package issues for you!")
        else:
            say("⚠️  Could not verify/fix broken packages (dpkg lock or dependency issue).")
            ok = False

    say("\n📋 Checking what needs updating...")
    simulate = host.query("simulate upgradable packages", ["apt-get", "-s", "dist-upgrade"])
    upgradable_lines: List[str] = [
        line
        for line in simulate.stdout.splitlines()
        if "Inst " in line or "upgradable" in line.lower()
    ]
    listed = host.query("list upgradable packages", ["apt", "list", "--upgradable"])
    upgrade_lines: List[str] = [
        line for line in listed.stdout.splitlines() if "upgradable" in line.lower()
    ]
    update_count: int = len(upgrade_lines) or len(upgradable_lines)

    if update_count > 0:
        say("I found " + str(update_count) + " updates available. Here are some highlights:")
        for line in (upgrade_lines or upgradable_lines)[:5]:
            say("   " + line)
        if host.dry_run:
            say("(Test mode: I would install these updates now)")
        else:
            upgrade = host.execRoot(
                "install system updates",
                _APT_ENV_PREFIX + ["apt-get", "dist-upgrade", "-y"] + _APT_OPTS,
            )
            if not upgrade.success:
                say("⚠️  Some packages couldn't be upgraded.")
                say("This is usually fine - they'll update later.")
                ok = False
            else:
                say("✅ All updates installed successfully!")
    else:
        say("Great news! Your system is already up to date.")

    say("\n🧹 Now let me clean up old stuff you don't need...")
    autoremove = runStep(
        host,
        say,
        "remove packages that are no longer needed",
        _APT_ENV_PREFIX + ["apt-get", "autoremove", "--purge", "-y"],
    )
    if not autoremove.success and not host.dry_run:
        ok = False

    clean = runStep(
        host,
        say,
        "clean up the package download cache",
        _APT_ENV_PREFIX + ["apt-get", "clean"],
    )
    if not clean.success and not host.dry_run:
        ok = False

    free_after: int = host.diskFreeBytes("/")
    delta_mb: int = formatBytesAsMb(free_after - free_before)
    notes: str = (
        "Updated & freed " + str(delta_mb) + "MB" if delta_mb > 0 else "Updated successfully"
    )
    return ChapterResult(
        3,
        "apt",
        "System Updates",
        ChapterOutcome.SUCCESS if ok else ChapterOutcome.ATTENTION,
        notes,
        space_delta_mb=delta_mb,
    )


def runPackageSanity(
    host: HostRuntime, config: RunConfig, say: Callable[[str], None]
) -> ChapterResult:
    del config
    say("\n🔍 Let me check for held packages or leftover package configurations...")

    has_apt_mark: bool = host.commandExists("apt-mark")
    has_dpkg_query: bool = host.commandExists("dpkg-query")
    if not has_apt_mark and not has_dpkg_query:
        say("APT/dpkg package tools are not available on this host.")
        return ChapterResult(
            4, "package-sanity", "Package Cleanup", ChapterOutcome.SKIPPED, "Non-APT system"
        )

    held_pkgs: List[str] = []
    if has_apt_mark:
        held_res = host.query("check held packages", ["apt-mark", "showhold"])
        held_pkgs = [ln.strip() for ln in held_res.stdout.splitlines() if ln.strip()]
        if held_pkgs:
            say("⚠️  These packages are being held back from updates:")
            for pkg in held_pkgs:
                say("   " + pkg)
        else:
            say("✅ No packages are being held back. Good!")

    rc_pkgs: List[str] = []
    if has_dpkg_query:
        rc_res = host.query(
            "check residual package configs",
            ["dpkg-query", "-W", "-f=${db:Status-Abbrev}\t${Package}\n"],
        )
        for line in rc_res.stdout.splitlines():
            parts = line.split("\t", 1)
            if len(parts) == 2 and parts[0].strip().startswith("rc") and parts[1].strip():
                rc_pkgs.append(parts[1].strip())

    ok: bool = True
    if rc_pkgs:
        say("\n🧹 Found " + str(len(rc_pkgs)) + " residual package config(s):")
        for pkg in rc_pkgs[:5]:
            say("   • " + pkg)
        purge = runStep(
            host,
            say,
            "purge residual package configurations",
            _APT_ENV_PREFIX + ["dpkg", "--purge"] + rc_pkgs,
            fail_msg="Could not purge residual package configurations.",
        )
        if not purge.success and not host.dry_run:
            ok = False
    else:
        say("✅ No residual package configurations found.")

    orphans: List[str] = []
    if host.commandExists("deborphan"):
        orphan_res = host.query("check orphaned libraries", ["deborphan"])
        orphans = [ln.strip() for ln in orphan_res.stdout.splitlines() if ln.strip()]
        if orphans:
            say(
                "\n💡 Found "
                + str(len(orphans))
                + " orphaned library package(s). Review with `sudo apt-get autoremove`:"
            )
            for pkg in orphans[:5]:
                say("   • " + pkg)

    if not ok:
        return ChapterResult(
            4,
            "package-sanity",
            "Package Cleanup",
            ChapterOutcome.ATTENTION,
            "Residual purge failed",
        )
    if rc_pkgs:
        note = (
            ("Would purge " if host.dry_run else "Purged ")
            + str(len(rc_pkgs))
            + " residual configs"
        )
    elif held_pkgs:
        note = "Found " + str(len(held_pkgs)) + " held package(s)"
    elif orphans:
        note = "Found " + str(len(orphans)) + " orphan(s)"
    else:
        note = "No issues found"
    return ChapterResult(4, "package-sanity", "Package Cleanup", ChapterOutcome.SUCCESS, note)


def runAutoUpdatesCheck(
    host: HostRuntime, config: RunConfig, say: Callable[[str], None]
) -> ChapterResult:
    del config
    say(
        "\n🔒 Automatic security updates keep your system patched in the background. "
        "Let me check if this is enabled..."
    )
    if not host.commandExists("dpkg-query"):
        say("APT package query tools are not available on this host.")
        return ChapterResult(
            20, "auto-updates", "Auto Updates", ChapterOutcome.SKIPPED, "Non-APT system"
        )

    pkg = host.query(
        "check unattended-upgrades package",
        ["dpkg-query", "-W", "-f=${Status}", "unattended-upgrades"],
    )
    if not pkg.success or "install ok installed" not in pkg.stdout:
        say("⚠️  Automatic updates are not installed!")
        say("I strongly recommend installing this for security:")
        say("sudo apt install unattended-upgrades")
        say("Then enable with: sudo dpkg-reconfigure unattended-upgrades")
        return ChapterResult(
            20, "auto-updates", "Auto Updates", ChapterOutcome.ATTENTION, "Not installed"
        )

    cfg = host.query("check unattended-upgrades configuration", ["apt-config", "dump"])
    match = re.search(
        r'APT::Periodic::Unattended-Upgrade\s+"([^"]*)"',
        cfg.stdout,
        re.IGNORECASE,
    )
    auto_val: str = match.group(1) if match else "0"

    log_path = Path("/var/log/unattended-upgrades/unattended-upgrades.log")
    if host.pathExists(log_path):
        log_text: str = ""
        try:
            log_text = host.readText(log_path)
        except Exception:
            tail_res = host.query(
                "read unattended-upgrades log",
                ["tail", "-n", "50", str(log_path)],
                as_root=True,
            )
            log_text = tail_res.stdout
        dates = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", log_text)
        if dates:
            say("Last automatic update check: " + dates[-1])

    if auto_val != "0":
        say("✅ Automatic security updates are ENABLED!")
        return ChapterResult(
            20, "auto-updates", "Auto Updates", ChapterOutcome.SUCCESS, "Auto-updates enabled"
        )

    say("⚠️  Automatic updates are DISABLED!")
    say("To enable: sudo dpkg-reconfigure unattended-upgrades")
    return ChapterResult(
        20, "auto-updates", "Auto Updates", ChapterOutcome.ATTENTION, "Auto-updates disabled"
    )
