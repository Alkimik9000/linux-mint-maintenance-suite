"""Chapter 2 — Homebrew updates via exec_user (never as root)."""

from __future__ import annotations

from typing import Callable

from mint_maintainer.model import ChapterOutcome, ChapterResult, RunConfig
from mint_maintainer.runtime import HostRuntime


def runHomebrewUpdates(
    host: HostRuntime,
    config: RunConfig,
    say: Callable[[str], None],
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
            num=2,
            slug="homebrew",
            summary_label="Homebrew Tools",
            outcome=ChapterOutcome.SUCCESS,
            notes="Not installed (optional)",
        )

    say("\nLet me check for updates to your command-line tools...")
    ok: bool = True

    say("\n🔧 Now I'm going to: check for new versions")
    if host.dry_run:
        say("   (Test mode: Just checking what would happen)")
        say("   Command: brew update")
    update = host.execUser("check for new versions", ["brew", "update"])
    if not update.success and not host.dry_run:
        ok = False
        say("⚠️  brew update did not succeed.")
    elif not host.dry_run:
        say("   ✅ Done! Everything completed successfully.")

    say("\n🔧 Now I'm going to: install the updates")
    if host.dry_run:
        say("   (Test mode: Just checking what would happen)")
        say("   Command: brew upgrade")
    upgrade = host.execUser("install the updates", ["brew", "upgrade"])
    if not upgrade.success and not host.dry_run:
        ok = False
        say("⚠️  brew upgrade did not succeed.")
    elif not host.dry_run:
        say("   ✅ Done! Everything completed successfully.")

    return ChapterResult(
        num=2,
        slug="homebrew",
        summary_label="Homebrew Tools",
        outcome=ChapterOutcome.SUCCESS if ok else ChapterOutcome.ATTENTION,
        notes="Tools updated" if ok else "Homebrew update failed",
    )
