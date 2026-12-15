# Linux Mint Maintenance Suite

<p align="center">
  <strong>21-chapter safety-first Linux maintenance &amp; disk-reclaim automation suite with dry-run previews, Timeshift checkpoints, and narrated reports.</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white" alt="Python"/>
  <img src="https://img.shields.io/badge/Linux%20Mint-87CF3E?logo=linuxmint&logoColor=white" alt="Linux Mint"/>
  <img src="https://img.shields.io/badge/Ubuntu%2024.04%20Base-E95420?logo=ubuntu&logoColor=white" alt="Ubuntu 24.04"/>
  <img src="https://img.shields.io/badge/deps-stdlib%20only-success" alt="stdlib only"/>
</p>

---

## Overview

`mint-maintainer.sh` keeps Linux Mint / Ubuntu systems updated, clean, and healthy — while writing a clear, plain-English TXT report summarizing every action and disk space reclaimed.

The engine is a **zero-pip** Python 3.12+ package (`mint_maintainer/`) behind a thin Bash launcher. All OS queries and mutations go through a single `HostRuntime` seam so dry-run cannot leak live `apt`/`sudo` side effects.

---

## Design Principles

- **Safety Checkpoints First:** Annotates the latest **Timeshift** snapshot before system changes (stdlib JSON; no `jq`).
- **Dry-Run Mode:** Mutations are structurally blocked (`execRoot` / `execUser` / `mutateJsonRoot` no-ops).
- **No Surprise Installs:** Missing optional tools are reported; use `--install-missing-tools` only when you opt in (default: off). Stopped daemons are never started by default.
- **Transparent Reporting:** Default live reports land under `$XDG_STATE_HOME/mint-maintainer/reports/` (desktop user aware under `sudo`). Dry-run writes a file only with `--report-dir` / `--save-report`.

---

## 21-Chapter Pipeline

1. **Safety & Core Updates:** Timeshift checkpoint, Homebrew CLI tools, APT core updates, package integrity checks.
2. **Desktop & Runtime Ecosystems:** Flatpak, Snap, Python tools, AppImage checks, device firmware (`fwupdmgr`), GNOME extensions.
3. **Deep Cleanup & Storage Health:** System logs, old kernels, Docker pruning, file search index, BleachBit, SSD `fstrim`, SMART health.
4. **GPU, Security & Summary:** Dynamic GPU check, unattended-upgrades verification, final space-reclaimed report.

> **Port status (Slice 2 tracer):** Chapters **1, 2, 3** and the **summary** run on the new engine. Chapters **4–20** are registered (TOC/summary parity) and return `Deferred (port pending)` until later slices. The previous monolithic Bash script is preserved at [`legacy/mint-maintainer.sh`](legacy/mint-maintainer.sh).

---

## Usage

```bash
# Preview without mutations (no report file by default)
bash mint-maintainer.sh dry-run

# Full maintenance pass
bash mint-maintainer.sh

# Tracer: only ported chapters
bash mint-maintainer.sh dry-run --only 1,2,3

# Save a dry-run report somewhere explicit
bash mint-maintainer.sh dry-run --report-dir /tmp/mint-reports
```

Equivalent module form:

```bash
PYTHONPATH=. python3 -m mint_maintainer dry-run --only 1,2,3
```

---

## Development

```bash
make test          # unittest (no pip deps)
make check         # compileall + bash -n + tests
```

Legacy script (unmodified original monolith):

```bash
bash legacy/mint-maintainer.sh dry-run
```
