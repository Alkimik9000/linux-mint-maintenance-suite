# Linux Mint Maintenance Suite

<p align="center">
  <strong>21-chapter safety-first Linux Mint &amp; Ubuntu maintenance and disk-reclaim suite with dry-run previews, Timeshift checkpoints, and plain-English reports.</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white" alt="Python 3.12+"/>
  <img src="https://img.shields.io/badge/Linux%20Mint%20%2F%20Ubuntu-87CF3E?logo=linuxmint&logoColor=white" alt="Linux Mint / Ubuntu"/>
  <img src="https://img.shields.io/badge/Dependencies-Stdlib%20Only-10B981" alt="Stdlib Only"/>
  <img src="https://img.shields.io/badge/Tests-51%20Unit%20Tests-10B981" alt="51 Unit Tests"/>
  <img src="https://img.shields.io/badge/License-MIT-blue" alt="MIT License"/>
</p>

---

## Operational Highlights

`mint-maintainer.sh` keeps Linux Mint and Ubuntu 24.04 workstations updated, clean, and verifiable while generating plain-English TXT and Markdown health reports:

- **Safety Checkpoints First:** Annotates the latest RSYNC Timeshift `info.json` atomically before system changes so rollback state stays traceable.
- **Dry-Run Mode Everywhere:** Preview every package cleanup, cache reclaim, and service check before modifying disk state.
- **Zero External Dependencies:** Pure Python 3.12 standard library plus Bash, verified across macOS and Linux via `make check` (`compileall` + `bash -n` + **51 unit tests**).
- **Predictable Behavior:** Never silently installs missing tools or starts unexpected background daemons unless explicitly opted in.

---

## Design Principles

- **Safety Checkpoints First:** Atomically annotates the latest RSYNC **Timeshift** `info.json` before system changes (stdlib JSON; no `jq`, idempotent marker).
- **Dry-Run Mode:** Mutations are structurally blocked (`execRoot` / `execUser` / `mutateJsonRoot` no-ops).
- **No Surprise Installs or Daemon Starts:** Missing optional tools are skipped/reported cleanly unless `--install-missing-tools` is passed, and stopped Docker daemons are never started automatically.
- **Transparent Reporting:** Live runs write reports under `$XDG_STATE_HOME/mint-maintainer/reports/` (desktop user owned under `sudo`). `dry-run` streams to stdout without writing a file unless `--report-dir` or `--save-report` is given.

---

## 21-Chapter Pipeline

All 21 chapters are implemented across four cohesive domain modules (`mint_maintainer/chapters/`):

1. **Safety & Core Updates (`safety_core.py`):**
   - Ch 1: Timeshift safety checkpoint
   - Ch 3: Non-interactive APT system updates & cleanup
   - Ch 4: Held package & residual (`rc`) package configuration check
   - Ch 20: Automatic security updates (`unattended-upgrades`) verification
2. **Desktop & Runtime Ecosystems (`ecosystems.py`):**
   - Ch 2: Homebrew CLI tools (desktop user context)
   - Ch 5: Flatpak apps & unused runtime cleanup
   - Ch 6: Snap refresh retention limit & disabled revision cleanup
   - Ch 7: Python CLI tools via `pipx`
   - Ch 8: Standalone AppImage & `/opt` application check
   - Ch 9: Device firmware (`fwupdmgr`) updates
   - Ch 13: GNOME desktop extensions updates
3. **Deep Cleanup & Storage (`cleanup_storage.py`):**
   - Ch 10: Systemd journal vacuuming (`2weeks` / `500M`)
   - Ch 11: Unused old kernel cleanup (`apt-get autoremove --purge`)
   - Ch 14: Safe Docker container/image/build-cache pruning (when running)
   - Ch 15: File search index refresh (`plocate` / `mlocate`)
   - Ch 16: BleachBit user cache & temp cleanup
   - Ch 17: SSD `fstrim` optimization
4. **Health Diagnostics & Summary (`health_security.py` + `report.py`):**
   - Ch 12: Physical drive SMART health (`zram` skipped)
   - Ch 18: Failed `systemd` services & recent critical log check
   - Ch 19: Dynamic GPU / `nvidia-smi` thermal & driver check
   - Ch 21: Final status table, disk space delta, reboot check & desktop notification

---

## Usage

```bash
# Preview all 21 chapters without making changes (stdout only)
bash mint-maintainer.sh dry-run
bash mint-maintainer.sh --dry-run

# Run full maintenance pass (live report saved under $XDG_STATE_HOME/mint-maintainer/reports/)
bash mint-maintainer.sh

# Filter chapters
bash mint-maintainer.sh dry-run --only 1,3,18,19
bash mint-maintainer.sh --skip 14,16

# Write report to an explicit directory (even in dry-run)
bash mint-maintainer.sh dry-run --report-dir /tmp/mint-reports

# Opt in to installing missing optional CLI helpers (pipx, smartmontools, plocate)
bash mint-maintainer.sh --install-missing-tools
```

Equivalent module invocation:

```bash
PYTHONPATH=. python3 -m mint_maintainer --help
```

---

## Development

```bash
make test          # stdlib unittest suite (macOS & Linux, no pip deps)
make check         # compileall + bash -n + unittest
```
