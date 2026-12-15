"""Shared chapter execution helpers (keeps 4 domain modules DRY)."""

from __future__ import annotations

from typing import Callable, List, Optional, Tuple

from mint_maintainer.model import RunConfig
from mint_maintainer.runtime import CommandResult, HostRuntime


def runStep(
    host: HostRuntime,
    say: Callable[[str], None],
    description: str,
    argv: List[str],
    *,
    as_user: bool = False,
    ok_codes: Tuple[int, ...] = (0,),
    fail_msg: Optional[str] = None,
    narrate_result: bool = True,
) -> CommandResult:
    """Narrate a mutating command, enforce dry-run via HostRuntime, and report result."""
    say("\n🔧 Now I'm going to: " + description)
    if host.dry_run:
        say("   (Test mode: Just checking what would happen)")
        say("   Command: " + " ".join(argv))
    res = host.execUser(description, argv) if as_user else host.execRoot(description, argv)
    if not host.dry_run and narrate_result:
        if res.exit_code in ok_codes:
            say("   ✅ Done! Everything completed successfully.")
        else:
            say("⚠️  " + (fail_msg or (description + " did not succeed.")))
    return res


def ensureToolOrOptInInstall(
    host: HostRuntime,
    config: RunConfig,
    say: Callable[[str], None],
    *,
    tool: str,
    package: str,
    description: str,
) -> bool:
    """Return True if tool exists (installing via apt-get only when opted in)."""
    if host.commandExists(tool):
        return True
    if config.install_missing_tools and host.commandExists("apt-get"):
        runStep(
            host,
            say,
            description,
            ["env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "install", "-y", package],
        )
    return host.commandExists(tool)
