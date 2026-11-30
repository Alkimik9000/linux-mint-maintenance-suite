# Linux Mint Maintenance Suite

<p align="center">
  <strong>21-chapter safety-first Linux maintenance &amp; disk-reclaim automation suite with dry-run previews, Timeshift checkpoints, and narrated reports.</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Bash-4EAA25?logo=gnu-bash&logoColor=white" alt="Bash"/>
  <img src="https://img.shields.io/badge/Linux%20Mint-87CF3E?logo=linuxmint&logoColor=white" alt="Linux Mint"/>
  <img src="https://img.shields.io/badge/Ubuntu%2024.04%20Base-E95420?logo=ubuntu&logoColor=white" alt="Ubuntu 24.04"/>
</p>

---

## Overview

`mint-maintainer.sh` keeps Linux Mint / Ubuntu systems updated, clean, and healthy in a single command — while writing a clear, plain-English TXT report summarizing every action and disk space reclaimed (e.g., **27 GB freed** in a single pass).

---

## Design Principles

- **Safety Checkpoints First:** Annotates the latest **Timeshift** snapshot before any system changes begin.
- **Dry-Run Mode:** Preview every check, package update, and cleanup impact before modifying the system.
- **Transparent Reporting:** Tracks per-chapter status and disk space delta in a human-readable summary report.

---

## 21-Chapter Pipeline

1. **Safety & Core Updates:** Timeshift checkpoint, Homebrew CLI tools, APT core updates, package integrity checks.
2. **Desktop & Runtime Ecosystems:** Flatpak, Snap, Python tools, AppImage checks, device firmware (`fwupdmgr`), GNOME extensions.
3. **Deep Cleanup & Storage Health:** System logs, old kernels, Docker container/image pruning, file search index, BleachBit temp cleanup, SSD `fstrim`, SMART drive health.
4. **GPU, Security & Summary:** NVIDIA driver/GPU check, unattended security update verification, and final space-reclaimed report.

---

## Usage

```bash
# Preview all 21 chapters without making changes
bash mint-maintainer.sh dry-run

# Run full maintenance pass
bash mint-maintainer.sh
```
