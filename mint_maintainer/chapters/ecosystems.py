"""Desktop & runtime ecosystem chapters: 2 (Homebrew), 5 (Flatpak), 6 (Snap), 7 (Python), 8 (Standalone), 9 (Firmware), 13 (GNOME)."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, List, Tuple

from mint_maintainer.chapters._shared import ensureToolOrOptInInstall, runStep
from mint_maintainer.model import ChapterOutcome, ChapterResult, RunConfig
from mint_maintainer.runtime import HostRuntime

_OPT_APP_CATALOG: List[Tuple[str, str, str]] = [
    ("balena-etcher", "Balena Etcher", "https://etcher.balena.io/"),
    ("jdownloader", "JDownloader", "Check built-in updater or https://jdownloader.org/"),
    ("mediaelch", "MediaElch", "https://www.kvibes.de/mediaelch/download/"),
    ("obsidian", "Obsidian", "Check in-app updates or https://obsidian.md/"),
    ("smartgit", "SmartGit", "Check Help → Check for Updates"),
    ("pdfstudio", "PDF Studio", "Check Help menu for updates"),
    ("wonderpen", "WonderPen", "Check in-app updates"),
    ("gitkraken", "GitKraken", "Updates automatically or check Help menu"),
    ("docker-desktop", "Docker Desktop", "Check system tray icon for updates"),
]


def runHomebrewUpdates(
    host: HostRuntime, config: RunConfig, say: Callable[[str], None]
) -> ChapterResult:
    del config
    say(
        "\n🍺 Homebrew manages special command-line tools that "
        "aren't in the regular software store."
    )
    if not host.commandExists("brew"):
        say(
            "You don't have Homebrew installed. That's fine - "
            "you probably don't need it unless you're a developer."
        )
        return ChapterResult(
            2, "homebrew", "Homebrew Tools", ChapterOutcome.SUCCESS, "Not installed (optional)"
        )

    say("\nLet me check for updates to your command-line tools...")
    upd = runStep(
        host, say, "check for new versions", ["brew", "update"], as_user=True, fail_msg="brew update did not succeed."
    )
    upg = runStep(
        host, say, "install the updates", ["brew", "upgrade"], as_user=True, fail_msg="brew upgrade did not succeed."
    )
    ok: bool = (upd.success and upg.success) or host.dry_run
    return ChapterResult(
        2,
        "homebrew",
        "Homebrew Tools",
        ChapterOutcome.SUCCESS if ok else ChapterOutcome.ATTENTION,
        "Tools updated" if ok else "Homebrew update failed",
    )


def runFlatpakUpdates(
    host: HostRuntime, config: RunConfig, say: Callable[[str], None]
) -> ChapterResult:
    del config
    say("\n📱 Flatpak apps run in their own sandbox and update independently.")
    if not host.commandExists("flatpak"):
        say("Flatpak isn't installed.")
        return ChapterResult(
            5, "flatpak", "Flatpak Apps", ChapterOutcome.SUCCESS, "Not installed (optional)"
        )

    remotes = host.query("list Flatpak remotes", ["flatpak", "remote-list"], as_user=True)
    remote_lines = [ln for ln in remotes.stdout.splitlines() if ln.strip()]
    if not remotes.success or not remote_lines:
        say("⚠️  Flatpak is installed but not set up yet.")
        say(
            "You can add Flathub with: flatpak remote-add --if-not-exists "
            "flathub https://flathub.org/repo/flathub.flatpakrepo"
        )
        return ChapterResult(
            5, "flatpak", "Flatpak Apps", ChapterOutcome.ATTENTION, "Not configured"
        )

    apps = host.query("list Flatpak apps", ["flatpak", "list", "--app"], as_user=True)
    app_count: int = len([ln for ln in apps.stdout.splitlines() if ln.strip()])
    say("You have " + str(app_count) + " Flatpak apps installed.")

    upd = runStep(host, say, "update all Flatpak apps", ["flatpak", "update", "-y"], as_user=True)
    unused = runStep(
        host,
        say,
        "remove unused Flatpak data",
        ["flatpak", "uninstall", "--unused", "-y"],
        as_user=True,
    )
    ok: bool = (upd.success and unused.success) or host.dry_run
    return ChapterResult(
        5,
        "flatpak",
        "Flatpak Apps",
        ChapterOutcome.SUCCESS if ok else ChapterOutcome.ATTENTION,
        (str(app_count) + " apps updated") if ok else "Flatpak update failed",
    )


def runSnapUpdates(
    host: HostRuntime, config: RunConfig, say: Callable[[str], None]
) -> ChapterResult:
    del config
    say("\n📦 Checking Snap applications for updates and old revisions...")
    if not host.commandExists("snap"):
        say("Snap isn't installed.")
        return ChapterResult(
            6, "snap", "Snap Apps", ChapterOutcome.SUCCESS, "Not installed (optional)"
        )

    ok: bool = True
    retain = host.query("read Snap retain setting", ["snap", "get", "system", "refresh.retain"])
    if retain.stdout.strip() != "2":
        set_res = runStep(
            host,
            say,
            "set Snap to keep only 2 old versions",
            ["snap", "set", "system", "refresh.retain=2"],
        )
        if not set_res.success and not host.dry_run:
            ok = False

    ref_res = runStep(host, say, "update all Snap applications", ["snap", "refresh"])
    if not ref_res.success and not host.dry_run:
        ok = False

    listed = host.query("list all Snap revisions", ["snap", "list", "--all"])
    old_snaps: List[Tuple[str, str]] = []
    for line in listed.stdout.splitlines():
        parts = line.split()
        if len(parts) < 4 or parts[0] == "Name":
            continue
        notes_tokens = [tok.strip().lower() for tok in parts[-1].split(",")]
        if "disabled" in notes_tokens:
            old_snaps.append((parts[0], parts[2]))

    if old_snaps:
        say("\n🧹 Removing " + str(len(old_snaps)) + " disabled Snap revision(s)...")
        for name, rev in old_snaps:
            rm_res = runStep(
                host,
                say,
                "remove old Snap " + name + " (rev " + rev + ")",
                ["snap", "remove", name, "--revision=" + rev],
            )
            if not rm_res.success and not host.dry_run:
                ok = False
        note = "Updated & cleaned " + str(len(old_snaps)) + " old revisions"
    else:
        say("✅ No old Snap versions to clean up.")
        note = "Updated, already clean"

    return ChapterResult(
        6,
        "snap",
        "Snap Apps",
        ChapterOutcome.SUCCESS if ok else ChapterOutcome.ATTENTION,
        note if ok else "Snap update failed",
    )


def runPythonToolsUpdates(
    host: HostRuntime, config: RunConfig, say: Callable[[str], None]
) -> ChapterResult:
    say("\n🐍 Checking user-installed Python CLI tools (pipx)...")
    say("Note: Ubuntu 24.04 protects system Python (PEP 668); use pipx for Python CLI tools.")

    has_pipx = ensureToolOrOptInInstall(
        host,
        config,
        say,
        tool="pipx",
        package="pipx",
        description="install pipx for safe Python package management",
    )
    if not has_pipx:
        say("pipx is not installed (skipping; pass --install-missing-tools to opt in).")
        return ChapterResult(
            7, "python", "Python Tools", ChapterOutcome.SUCCESS, "Not installed (optional)"
        )

    listed = host.query("list pipx packages", ["pipx", "list", "--short"], as_user=True)
    pkgs = [ln.strip() for ln in listed.stdout.splitlines() if ln.strip()]
    if not pkgs:
        say("No pipx applications installed.")
        return ChapterResult(
            7, "python", "Python Tools", ChapterOutcome.SUCCESS, "No pipx apps installed"
        )

    upd = runStep(host, say, "upgrade all pipx-managed applications", ["pipx", "upgrade-all"], as_user=True)
    ok: bool = upd.success or host.dry_run
    return ChapterResult(
        7,
        "python",
        "Python Tools",
        ChapterOutcome.SUCCESS if ok else ChapterOutcome.ATTENTION,
        (str(len(pkgs)) + " pipx apps updated") if ok else "Pipx upgrade failed",
    )


def runStandaloneAppsCheck(
    host: HostRuntime, config: RunConfig, say: Callable[[str], None]
) -> ChapterResult:
    del config
    say("\n🎯 Checking for standalone AppImage and /opt applications...")
    home: Path = host.desktopUserHome()
    search_roots: List[Path] = [
        home / "Downloads",
        home / ".local" / "bin",
        home / "Applications",
        Path("/opt"),
    ]
    appimages: List[Path] = host.findFiles(search_roots, "*.AppImage", max_depth=3)

    if appimages:
        say("\n📋 Found " + str(len(appimages)) + " AppImage application(s):")
        for app in appimages[:10]:
            say("   • " + app.stem)
        if len(appimages) > 10:
            say("   ... and " + str(len(appimages) - 10) + " more")
    else:
        say("✅ No AppImage applications found.")

    opt_entries: List[str] = sorted(host.listDirNames(Path("/opt")))
    found_opt: List[Tuple[str, str]] = []
    seen_names: set[str] = set()
    for entry in opt_entries:
        low: str = entry.lower()
        for key, display, hint in _OPT_APP_CATALOG:
            matched: bool = low.startswith("pdfstudio") if key == "pdfstudio" else (low == key)
            if matched and display not in seen_names:
                seen_names.add(display)
                found_opt.append((display, hint))

    if found_opt:
        say("\n📋 Found " + str(len(found_opt)) + " standalone application(s) in /opt:")
        for display, hint in found_opt:
            say("   • " + display + ": " + hint)

    n_app, n_opt = len(appimages), len(found_opt)
    if n_app == 0 and n_opt == 0:
        note = "None found"
    elif n_app > 0 and n_opt > 0:
        note = "Found " + str(n_app) + " AppImages, " + str(n_opt) + " /opt apps"
    elif n_app > 0:
        note = "Found " + str(n_app) + " AppImages"
    else:
        note = "Found " + str(n_opt) + " /opt apps"
    return ChapterResult(8, "standalone", "AppImage Check", ChapterOutcome.SUCCESS, note)


def runFirmwareUpdates(
    host: HostRuntime, config: RunConfig, say: Callable[[str], None]
) -> ChapterResult:
    del config
    say("\n🔧 Checking device firmware updates (BIOS/UEFI, NVMe, peripherals)...")
    if not host.commandExists("fwupdmgr"):
        say("Firmware updater not installed. Install with: sudo apt install fwupd")
        return ChapterResult(
            9, "firmware", "Firmware Updates", ChapterOutcome.SKIPPED, "fwupd not installed"
        )

    refresh = runStep(
        host,
        say,
        "refresh firmware update metadata",
        ["fwupdmgr", "refresh"],
        ok_codes=(0, 2),
        fail_msg="Firmware metadata refresh failed.",
    )
    updates = host.query("check firmware updates", ["fwupdmgr", "get-updates"], as_root=True)
    combined: str = (updates.stdout + "\n" + updates.stderr).lower()

    if (
        updates.exit_code == 2
        or "no updates available" in combined
        or "no updatable devices" in combined
    ):
        say("✅ All firmware is up to date!")
        ok = host.dry_run or (refresh.exit_code in (0, 2))
        return ChapterResult(
            9,
            "firmware",
            "Firmware Updates",
            ChapterOutcome.SUCCESS if ok else ChapterOutcome.ATTENTION,
            "All up to date" if ok else "Firmware refresh failed",
        )

    if updates.exit_code != 0:
        say("⚠️  Could not check firmware updates.")
        return ChapterResult(
            9, "firmware", "Firmware Updates", ChapterOutcome.ATTENTION, "Firmware check failed"
        )

    if host.dry_run:
        say("Available firmware updates:")
        for line in updates.stdout.splitlines()[:8]:
            if line.strip():
                say("   " + line)
        return ChapterResult(
            9,
            "firmware",
            "Firmware Updates",
            ChapterOutcome.SUCCESS,
            "Updates available (dry-run)",
        )

    upd = runStep(
        host,
        say,
        "install firmware updates",
        ["fwupdmgr", "update", "-y"],
        ok_codes=(0, 2),
        fail_msg="Firmware update failed.",
    )
    if upd.exit_code in (0, 2) and refresh.exit_code in (0, 2):
        say("⚠️  IMPORTANT: You may need to restart your computer for firmware updates!")
        return ChapterResult(
            9,
            "firmware",
            "Firmware Updates",
            ChapterOutcome.SUCCESS,
            "Updates installed - restart needed",
        )
    return ChapterResult(
        9, "firmware", "Firmware Updates", ChapterOutcome.ATTENTION, "Firmware update failed"
    )


def runGnomeExtensions(
    host: HostRuntime, config: RunConfig, say: Callable[[str], None]
) -> ChapterResult:
    del config
    say("\n🧩 Checking desktop GNOME extensions for updates...")
    if not host.commandExists("gnome-extensions"):
        say("GNOME extensions CLI not present.")
        return ChapterResult(
            13,
            "gnome-extensions",
            "GNOME Extensions",
            ChapterOutcome.SUCCESS,
            "Not available (optional)",
        )

    listed = host.query(
        "list enabled GNOME extensions",
        ["gnome-extensions", "list", "--enabled"],
        as_user=True,
    )
    enabled = [ln.strip() for ln in listed.stdout.splitlines() if ln.strip()]
    if not enabled:
        say("No extensions are currently enabled.")
        return ChapterResult(
            13,
            "gnome-extensions",
            "GNOME Extensions",
            ChapterOutcome.SUCCESS,
            "No extensions enabled",
        )

    say("You have " + str(len(enabled)) + " extension(s) enabled.")
    upd = runStep(
        host,
        say,
        "update GNOME extensions",
        ["gnome-extensions", "update"],
        as_user=True,
    )
    ok: bool = upd.success or host.dry_run
    return ChapterResult(
        13,
        "gnome-extensions",
        "GNOME Extensions",
        ChapterOutcome.SUCCESS if ok else ChapterOutcome.ATTENTION,
        (str(len(enabled)) + " extensions updated") if ok else "Extensions update failed",
    )
