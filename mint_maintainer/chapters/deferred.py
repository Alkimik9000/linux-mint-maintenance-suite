"""Placeholder handler for chapters not yet ported (Slices 3–4)."""

from __future__ import annotations

from typing import Callable

from mint_maintainer.model import ChapterOutcome, ChapterResult, ChapterSpec, RunConfig
from mint_maintainer.runtime import HostRuntime


def runDeferredChapter(
    spec: ChapterSpec,
) -> Callable[[HostRuntime, RunConfig, Callable[[str], None]], ChapterResult]:
    def handler(
        host: HostRuntime,
        config: RunConfig,
        say: Callable[[str], None],
    ) -> ChapterResult:
        del host, config
        say(
            "This chapter is registered but not yet ported to the "
            "HostRuntime engine. Legacy behavior lives in "
            "legacy/mint-maintainer.sh until Slice 3–4 lands."
        )
        return ChapterResult(
            num=spec.num,
            slug=spec.slug,
            summary_label=spec.summary_label,
            outcome=ChapterOutcome.DEFERRED,
            notes="Port pending",
        )

    return handler
