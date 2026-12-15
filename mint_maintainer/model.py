"""Domain model: chapter registry records and run results."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, List, Optional, Protocol


class ChapterOutcome(str, Enum):
    SUCCESS = "success"
    ATTENTION = "attention"
    SKIPPED = "skipped"
    DEFERRED = "deferred"


@dataclass(frozen=True)
class ChapterSpec:
    num: int
    slug: str
    title: str
    toc_label: str
    summary_label: str
    required_tool: Optional[str]
    on_missing: str  # "skip" | "attention" | "optional"


@dataclass
class ChapterResult:
    num: int
    slug: str
    summary_label: str
    outcome: ChapterOutcome
    notes: str
    space_delta_mb: int = 0
    messages: List[str] = field(default_factory=list)


@dataclass
class RunConfig:
    dry_run: bool = False
    report_dir: Optional[str] = None
    save_report: bool = False
    only_chapters: Optional[List[int]] = None
    skip_chapters: Optional[List[int]] = None
    install_missing_tools: bool = False


@dataclass
class RunMetrics:
    initial_free_bytes: int
    final_free_bytes: int
    reboot_required: bool
    system_label: str
    desktop_label: str


@dataclass
class CommandRecord:
    kind: str  # "query" | "exec_root" | "exec_user" | "mutate_json"
    argv: List[str]
    description: str
    dry_run_blocked: bool = False


class ChapterHandler(Protocol):
    def __call__(
        self,
        host: "HostRuntime",
        config: RunConfig,
        say: Callable[[str], None],
    ) -> ChapterResult:
        ...


# Forward ref for typing only; runtime imported by handlers.
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mint_maintainer.runtime import HostRuntime
