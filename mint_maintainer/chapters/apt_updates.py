"""Chapter 3 — APT updates (safe, noninteractive, dry-run sealed)."""

from __future__ import annotations

from typing import Callable, List

from mint_maintainer.model import ChapterOutcome, ChapterResult, RunConfig
from mint_maintainer.runtime import HostRuntime
from mint_maintainer.utils import formatBytesAsMb


_APT_ENV_PREFIX: List[str] = [
    "env",
    "DEBIAN_FRONTEND=noninteractive",
]

_APT_OPTS: List[str] = [
    "-o",
    "Dpkg::Options::=--force-confdef",
    "-o",
    "Dpkg::Options::=--force-confold",
    "-o",
    "APT::Get::Always-Include-Phased-Updates=true",
]


def runAptUpdates(
    host: HostRuntime,
    config: RunConfig,
    say: Callable[[str], None],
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

    say("\n🔧 Now I'm going to: refresh the list of available updates")
    if host.dry_run:
        say("   (Test mode: Just checking what would happen)")
        say("   Command: apt-get update")
    update = host.execRoot(
        "refresh the list of available updates",
        _APT_ENV_PREFIX + ["apt-get", "update"],
    )
    if not update.success and not host.dry_run:
        ok = False
        say("⚠️  apt-get update did not succeed.")
    elif not host.dry_run:
        say("   ✅ Done! Everything completed successfully.")

    say("\n🔧 Let me make sure nothing is broken before we start...")
    # Dry-run must NOT mutate — fix-broken is a mutation.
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
            say(
                "⚠️  Could not verify/fix broken packages "
                "(dpkg lock or dependency issue)."
            )
            ok = False

    say("\n📋 Checking what needs updating...")
    simulate = host.query(
        "simulate upgradable packages",
        ["apt-get", "-s", "dist-upgrade"],
        as_root=False,
    )
    upgradable_lines: List[str] = [
        line
        for line in simulate.stdout.splitlines()
        if "Inst " in line or "upgradable" in line.lower()
    ]
    # Prefer `apt list --upgradable` style count when available.
    listed = host.query(
        "list upgradable packages",
        ["apt", "list", "--upgradable"],
    )
    upgrade_lines: List[str] = [
        line
        for line in listed.stdout.splitlines()
        if "upgradable" in line.lower()
    ]
    update_count: int = len(upgrade_lines)
    if update_count == 0 and upgradable_lines:
        update_count = len(upgradable_lines)

    if update_count > 0:
        say(
            "I found "
            + str(update_count)
            + " updates available. Here are some highlights:"
        )
        for line in (upgrade_lines or upgradable_lines)[:5]:
            say("   " + line)
        if host.dry_run:
            say("(Test mode: I would install these updates now)")
        else:
            upgrade = host.execRoot(
                "install system updates",
                _APT_ENV_PREFIX
                + ["apt-get", "dist-upgrade", "-y"]
                + _APT_OPTS,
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
    say("\n🔧 Now I'm going to: remove packages that are no longer needed")
    if host.dry_run:
        say("   (Test mode: Just checking what would happen)")
        say("   Command: apt-get autoremove --purge -y")
    autoremove = host.execRoot(
        "remove packages that are no longer needed",
        _APT_ENV_PREFIX + ["apt-get", "autoremove", "--purge", "-y"],
    )
    if not autoremove.success and not host.dry_run:
        ok = False

    say("\n🔧 Now I'm going to: clean up the package download cache")
    if host.dry_run:
        say("   (Test mode: Just checking what would happen)")
        say("   Command: apt-get clean")
    clean = host.execRoot(
        "clean up the package download cache",
        _APT_ENV_PREFIX + ["apt-get", "clean"],
    )
    if not clean.success and not host.dry_run:
        ok = False

    free_after: int = host.diskFreeBytes("/")
    delta_mb: int = formatBytesAsMb(free_after - free_before)
    notes: str
    if delta_mb > 0:
        notes = "Updated & freed " + str(delta_mb) + "MB"
    else:
        notes = "Updated successfully"

    return ChapterResult(
        num=3,
        slug="apt",
        summary_label="System Updates",
        outcome=ChapterOutcome.SUCCESS if ok else ChapterOutcome.ATTENTION,
        notes=notes,
        space_delta_mb=delta_mb,
    )
