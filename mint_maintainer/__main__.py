"""CLI entry: python3 -m mint_maintainer [dry-run] [--report-dir DIR] ..."""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from mint_maintainer.model import RunConfig
from mint_maintainer.pipeline import runPipeline
from mint_maintainer.runtime import RealHostRuntime


def parseOnlyList(raw: Optional[str]) -> Optional[List[int]]:
    if not raw:
        return None
    values: List[int] = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        values.append(int(part))
    return values or None


def buildParser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mint-maintainer",
        description=(
            "Linux Mint / Ubuntu maintenance suite "
            "(dry-run safe, Timeshift-aware, narrated report)."
        ),
    )
    parser.add_argument(
        "mode",
        nargs="?",
        default="",
        help="Pass 'dry-run' to simulate without mutations",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate without mutations (same as positional dry-run)",
    )
    parser.add_argument(
        "--report-dir",
        default=None,
        help="Directory for the TXT report (implies writing a report)",
    )
    parser.add_argument(
        "--save-report",
        action="store_true",
        help="In dry-run, still write a report under the default XDG path",
    )
    parser.add_argument(
        "--only",
        default=None,
        help="Comma-separated chapter numbers to run (e.g. 1,2,3)",
    )
    parser.add_argument(
        "--skip",
        default=None,
        help="Comma-separated chapter numbers to skip",
    )
    parser.add_argument(
        "--install-missing-tools",
        action="store_true",
        help="Opt-in: allow chapters to install missing tools (default: off)",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = buildParser()
    args = parser.parse_args(argv)

    dry_run: bool = bool(args.dry_run) or (args.mode == "dry-run")
    config = RunConfig(
        dry_run=dry_run,
        report_dir=args.report_dir,
        save_report=bool(args.save_report) or bool(args.report_dir),
        only_chapters=parseOnlyList(args.only),
        skip_chapters=parseOnlyList(args.skip),
        install_missing_tools=bool(args.install_missing_tools),
    )
    host = RealHostRuntime(dry_run=dry_run)
    results = runPipeline(host, config)
    attention: int = sum(
        1 for result in results if result.outcome.value == "attention"
    )
    return 1 if attention > 5 else 0


if __name__ == "__main__":
    sys.exit(main())
