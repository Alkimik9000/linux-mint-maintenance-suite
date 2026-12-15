"""Shared helpers used across chapters and the runtime."""

from __future__ import annotations

import os
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple


CH_WIDTH: int = 72

STATUS_SUCCESS: str = "✅ Success"
STATUS_ATTENTION: str = "⚠️ Needs Attention"
STATUS_SKIPPED: str = "Skipped"
STATUS_DEFERRED: str = "Deferred (port pending)"
STATUS_COMPLETE: str = "✅ Complete"


def wrapText(text: str, width: int = CH_WIDTH) -> List[str]:
    """Word-wrap text to a fixed column width (fold -s style)."""
    lines: List[str] = []
    for raw_line in text.splitlines() or [""]:
        if raw_line == "":
            lines.append("")
            continue
        remaining: str = raw_line
        while len(remaining) > width:
            split_at: int = remaining.rfind(" ", 0, width + 1)
            if split_at <= 0:
                split_at = width
            lines.append(remaining[:split_at].rstrip())
            remaining = remaining[split_at:].lstrip()
        lines.append(remaining)
    return lines


def formatBytesAsMb(delta_bytes: int) -> int:
    """Convert a byte delta to whole megabytes (truncating toward zero)."""
    return int(delta_bytes // (1024 * 1024))


def resolveDesktopUser() -> Tuple[str, int, int, Path]:
    """
    Resolve the interactive desktop user when the process may be root.

    Returns (username, uid, gid, home_path).
    """
    sudo_user: Optional[str] = os.environ.get("SUDO_USER")
    if sudo_user and sudo_user != "root":
        try:
            import pwd

            info = pwd.getpwnam(sudo_user)
            return (info.pw_name, info.pw_uid, info.pw_gid, Path(info.pw_dir))
        except KeyError:
            pass

    uid: int = os.getuid()
    try:
        import pwd

        info = pwd.getpwuid(uid)
        return (info.pw_name, info.pw_uid, info.pw_gid, Path(info.pw_dir))
    except KeyError:
        home: Path = Path(os.environ.get("HOME", "/tmp"))
        return (os.environ.get("USER", "user"), uid, os.getgid(), home)


def resolveReportDir(
    explicit_dir: Optional[str],
    dry_run: bool,
    save_report: bool,
) -> Optional[Path]:
    """
    Choose where to write the report file.

    dry-run writes nothing unless --report-dir or --save-report is set.
    Default live path: $XDG_STATE_HOME/mint-maintainer/reports
    (resolved for the desktop user when running under sudo).
    """
    if explicit_dir:
        return Path(explicit_dir).expanduser()

    if dry_run and not save_report:
        return None

    _username, _uid, _gid, home = resolveDesktopUser()
    xdg_state: Optional[str] = os.environ.get("XDG_STATE_HOME")
    if xdg_state:
        base: Path = Path(xdg_state)
    else:
        base = home / ".local" / "state"
    return base / "mint-maintainer" / "reports"


def detectOsLabel(os_release_text: str) -> str:
    """Build a short OS label from /etc/os-release contents."""
    values: Dict[str, str] = {}
    for line in os_release_text.splitlines():
        if "=" not in line:
            continue
        key, raw = line.split("=", 1)
        values[key] = raw.strip().strip('"')
    pretty: str = values.get("PRETTY_NAME") or values.get("NAME") or "Linux"
    return pretty


def detectDesktopLabel(environ: Dict[str, str]) -> str:
    """Detect desktop environment from environment variables."""
    for key in ("XDG_CURRENT_DESKTOP", "DESKTOP_SESSION", "XDG_SESSION_DESKTOP"):
        value: Optional[str] = environ.get(key)
        if value:
            return value.split(":")[0].strip()
    return "unknown desktop"


def buildMaintNote(now: Optional[datetime] = None) -> str:
    """Build the Timeshift checkpoint comment body (idempotent marker)."""
    stamp: datetime = now or datetime.now()
    pretty_date: str = stamp.strftime("%A, %B %d, %Y")
    pretty_time: str = stamp.strftime("%I:%M %p")
    iso_ts: str = stamp.strftime("%Y-%m-%d %H:%M:%S")
    lines: List[str] = [
        "🔧 SYSTEM MAINTENANCE CHECKPOINT",
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        "📅 Date: " + pretty_date,
        "🕐 Time: " + pretty_time,
        "",
        "✅ This snapshot was marked before running:",
        "   • System updates (APT, Flatpak, Snap)",
        "   • Security patches",
        "   • Cleanup operations",
        "   • Firmware updates",
        "",
        "💡 Safe to restore if any issues occur after maintenance.",
        "",
        "Created by: System Maintenance Script",
        "Timestamp: " + iso_ts,
        "mint-maintainer-marker: v1",
    ]
    return "\n".join(lines)


def parseTimeshiftBackend(list_output: str) -> str:
    """Extract Timeshift backend name from `timeshift --list` output."""
    match = re.search(r"Backend\s*:\s*(\S+)", list_output, re.IGNORECASE)
    if match:
        return match.group(1).upper()
    return "RSYNC"


def parseTimeshiftSnapshotLocation(list_output: str) -> Optional[str]:
    """Extract snapshot location path from `timeshift --list` output."""
    match = re.search(
        r"Snapshot\s+[Ll]ocation\s*:\s*(.+)$",
        list_output,
        re.IGNORECASE | re.MULTILINE,
    )
    if match:
        return match.group(1).strip()
    return None


def hasMaintMarker(comments: str) -> bool:
    """True when comments already contain our idempotent checkpoint marker."""
    return "mint-maintainer-marker: v1" in comments


def prependComment(existing: Optional[str], note: str) -> str:
    """Prepend a maintenance note to existing Timeshift comments."""
    if existing and existing.strip():
        if hasMaintMarker(existing):
            return existing
        return note + "\n\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n" + existing
    return note
