"""HostRuntime seam: all OS queries and mutations pass through here."""

from __future__ import annotations

import fnmatch
import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Protocol, Tuple

from mint_maintainer.model import CommandRecord
from mint_maintainer.utils import resolveDesktopUser

_ATOMIC_ROOT_WRITE_SCRIPT: str = "\n".join(
    [
        "import os, sys, tempfile",
        "from pathlib import Path",
        "p = Path(sys.argv[1])",
        "st = p.stat()",
        "payload = sys.stdin.read()",
        "fd, tmp = tempfile.mkstemp(prefix=p.name + '.', suffix='.tmp', dir=str(p.parent))",
        "try:",
        "    with os.fdopen(fd, 'w', encoding='utf-8') as h:",
        "        h.write(payload); h.flush(); os.fsync(h.fileno())",
        "    os.chown(tmp, st.st_uid, st.st_gid)",
        "    os.chmod(tmp, st.st_mode & 0o7777)",
        "    os.replace(tmp, p)",
        "except Exception:",
        "    if os.path.exists(tmp): os.unlink(tmp)",
        "    raise",
    ]
)


@dataclass
class CommandResult:
    success: bool
    exit_code: int
    stdout: str
    stderr: str


class HostRuntime(Protocol):
    """Small public interface chapters depend on (deep module boundary)."""

    dry_run: bool

    def commandExists(self, name: str) -> bool: ...
    def query(
        self,
        description: str,
        argv: List[str],
        *,
        as_root: bool = False,
        as_user: bool = False,
    ) -> CommandResult: ...
    def execRoot(self, description: str, argv: List[str]) -> CommandResult: ...
    def execUser(self, description: str, argv: List[str]) -> CommandResult: ...
    def mutateJsonRoot(
        self,
        description: str,
        path: Path,
        mutator: Callable[[Dict[str, Any]], Dict[str, Any]],
    ) -> CommandResult: ...
    def diskFreeBytes(self, mount: str = "/") -> int: ...
    def pathExists(self, path: Path) -> bool: ...
    def listDirNames(self, path: Path) -> List[str]: ...
    def readText(self, path: Path) -> str: ...
    def readJson(self, path: Path) -> Dict[str, Any]: ...
    def getEnviron(self) -> Dict[str, str]: ...
    def getCommandLog(self) -> List[CommandRecord]: ...
    def rebootRequired(self) -> bool: ...
    def desktopUserName(self) -> str: ...
    def desktopUserHome(self) -> Path: ...
    def fileMtimeEpoch(self, path: Path) -> Optional[float]: ...
    def findFiles(self, roots: List[Path], pattern: str, max_depth: int = 3) -> List[Path]: ...


def _buildDesktopUserExecContext() -> Tuple[
    Optional[int], Optional[int], Optional[List[int]], Optional[Dict[str, str]]
]:
    """Return (uid, gid, extra_groups, env) for running as desktop user under root."""
    if os.geteuid() != 0:
        return (None, None, None, None)
    username, uid, gid, home = resolveDesktopUser()
    if uid == 0:
        return (None, None, None, None)

    env: Dict[str, str] = dict(os.environ)
    env["HOME"] = str(home)
    env["USER"] = username
    env["LOGNAME"] = username
    runtime_dir = Path("/run/user/" + str(uid))
    if runtime_dir.is_dir():
        env["XDG_RUNTIME_DIR"] = str(runtime_dir)
        dbus_sock = runtime_dir / "bus"
        if dbus_sock.exists():
            env["DBUS_SESSION_BUS_ADDRESS"] = "unix:path=" + str(dbus_sock)

    extra_groups: Optional[List[int]] = None
    try:
        extra_groups = os.getgrouplist(username, gid)
    except OSError:
        extra_groups = None
    return (uid, gid, extra_groups, env)


def _runSubprocess(
    argv: List[str],
    *,
    user_uid: Optional[int] = None,
    user_gid: Optional[int] = None,
    extra_groups: Optional[List[int]] = None,
    env: Optional[Dict[str, str]] = None,
    input_text: Optional[str] = None,
) -> CommandResult:
    kwargs: Dict[str, Any] = {"args": argv, "capture_output": True, "text": True}
    if env is not None:
        kwargs["env"] = env
    if input_text is not None:
        kwargs["input"] = input_text
    if user_uid is not None:
        kwargs["user"] = user_uid
        if user_gid is not None:
            kwargs["group"] = user_gid
        if extra_groups is not None:
            kwargs["extra_groups"] = extra_groups
    try:
        completed = subprocess.run(**kwargs)
        return CommandResult(
            success=(completed.returncode == 0),
            exit_code=completed.returncode,
            stdout=completed.stdout or "",
            stderr=completed.stderr or "",
        )
    except FileNotFoundError as exc:
        return CommandResult(False, 127, "", str(exc))
    except PermissionError as exc:
        return CommandResult(False, 126, "", str(exc))


def _writeAtomicPreservingMetadata(path: Path, payload: str) -> None:
    original_stat = path.stat()
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.chown(tmp_name, original_stat.st_uid, original_stat.st_gid)
        os.chmod(tmp_name, original_stat.st_mode & 0o7777)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


@dataclass
class _RecordedRuntimeMixin:
    """Shared log recording and dry-run mutation gate."""

    dry_run: bool = False
    _log: List[CommandRecord] = field(default_factory=list)

    def getCommandLog(self) -> List[CommandRecord]:
        return list(self._log)

    def _record(
        self, kind: str, description: str, argv: List[str], dry_run_blocked: bool = False
    ) -> None:
        self._log.append(
            CommandRecord(kind=kind, argv=list(argv), description=description, dry_run_blocked=dry_run_blocked)
        )

    def _blockIfDryRun(self, kind: str, description: str, argv: List[str]) -> Optional[CommandResult]:
        if not self.dry_run:
            return None
        self._record(kind, description, argv, dry_run_blocked=True)
        return CommandResult(True, 0, "", "dry-run: mutation blocked")


@dataclass
class RealHostRuntime(_RecordedRuntimeMixin):
    """Live host adapter. Mutations honor dry_run by becoming no-ops."""

    def getEnviron(self) -> Dict[str, str]:
        return dict(os.environ)

    def commandExists(self, name: str) -> bool:
        return shutil.which(name) is not None

    def pathExists(self, path: Path) -> bool:
        return path.exists()

    def listDirNames(self, path: Path) -> List[str]:
        if not path.is_dir():
            return []
        try:
            return sorted([entry.name for entry in path.iterdir()], reverse=True)
        except OSError:
            return []

    def readText(self, path: Path) -> str:
        return path.read_text(encoding="utf-8")

    def readJson(self, path: Path) -> Dict[str, Any]:
        return json.loads(self.readText(path))

    def diskFreeBytes(self, mount: str = "/") -> int:
        return int(shutil.disk_usage(mount).free)

    def rebootRequired(self) -> bool:
        return Path("/var/run/reboot-required").exists()

    def desktopUserName(self) -> str:
        return resolveDesktopUser()[0]

    def desktopUserHome(self) -> Path:
        return resolveDesktopUser()[3]

    def fileMtimeEpoch(self, path: Path) -> Optional[float]:
        try:
            return float(path.stat().st_mtime)
        except OSError:
            return None

    def findFiles(self, roots: List[Path], pattern: str, max_depth: int = 3) -> List[Path]:
        if max_depth <= 0:
            return []
        found: set[Path] = set()
        for root in roots:
            if not root.is_dir():
                continue
            for dirpath, dirnames, filenames in os.walk(root, onerror=lambda _err: None):
                rel_parts = Path(dirpath).relative_to(root).parts
                if len(rel_parts) >= max_depth - 1:
                    dirnames[:] = []
                for filename in filenames:
                    if fnmatch.fnmatch(filename, pattern):
                        found.add(Path(dirpath) / filename)
        return sorted(found)

    def query(
        self,
        description: str,
        argv: List[str],
        *,
        as_root: bool = False,
        as_user: bool = False,
    ) -> CommandResult:
        effective: List[str] = list(argv)
        uid: Optional[int] = None
        gid: Optional[int] = None
        extra_groups: Optional[List[int]] = None
        env: Optional[Dict[str, str]] = None
        if as_root and os.geteuid() != 0:
            effective = ["sudo", "--"] + effective
        elif as_user:
            uid, gid, extra_groups, env = _buildDesktopUserExecContext()
        self._record("query", description, effective)
        return _runSubprocess(
            effective, user_uid=uid, user_gid=gid, extra_groups=extra_groups, env=env
        )

    def execRoot(self, description: str, argv: List[str]) -> CommandResult:
        effective = list(argv) if os.geteuid() == 0 else ["sudo", "--"] + list(argv)
        blocked = self._blockIfDryRun("exec_root", description, effective)
        if blocked is not None:
            return blocked
        self._record("exec_root", description, effective)
        return _runSubprocess(effective)

    def execUser(self, description: str, argv: List[str]) -> CommandResult:
        blocked = self._blockIfDryRun("exec_user", description, list(argv))
        if blocked is not None:
            return blocked
        uid, gid, extra_groups, env = _buildDesktopUserExecContext()
        self._record("exec_user", description, list(argv))
        return _runSubprocess(argv, user_uid=uid, user_gid=gid, extra_groups=extra_groups, env=env)

    def mutateJsonRoot(
        self,
        description: str,
        path: Path,
        mutator: Callable[[Dict[str, Any]], Dict[str, Any]],
    ) -> CommandResult:
        """Atomically update a root-owned JSON file, using sudo if unprivileged."""
        argv_desc: List[str] = ["mutate-json", str(path)]
        blocked = self._blockIfDryRun("mutate_json", description, argv_desc)
        if blocked is not None:
            return blocked

        self._record("mutate_json", description, argv_desc)
        try:
            try:
                data: Dict[str, Any] = self.readJson(path)
            except OSError:
                if os.geteuid() == 0:
                    raise
                cat_res = _runSubprocess(["sudo", "--", "cat", str(path)])
                if not cat_res.success:
                    return cat_res
                data = json.loads(cat_res.stdout)

            updated: Dict[str, Any] = mutator(data)
            payload: str = json.dumps(updated, indent=2, ensure_ascii=False) + "\n"
            if os.geteuid() == 0:
                _writeAtomicPreservingMetadata(path, payload)
                return CommandResult(True, 0, "", "")

            return _runSubprocess(
                ["sudo", "--", sys.executable, "-c", _ATOMIC_ROOT_WRITE_SCRIPT, str(path)],
                input_text=payload,
            )
        except Exception as exc:
            return CommandResult(False, 1, "", str(exc))


@dataclass
class FakeHostRuntime(_RecordedRuntimeMixin):
    """In-memory host for behavioral tests (no live OS mutation)."""

    free_bytes: int = 50 * 1024 * 1024 * 1024
    reboot_required_flag: bool = False
    user_name: str = "testuser"
    user_home: Path = Path("/home/testuser")
    environ: Dict[str, str] = field(default_factory=dict)
    existing_commands: Dict[str, bool] = field(default_factory=dict)
    path_contents: Dict[str, str] = field(default_factory=dict)
    dir_listings: Dict[str, List[str]] = field(default_factory=dict)
    query_responses: Dict[str, CommandResult] = field(default_factory=dict)
    json_store: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    file_mtimes: Dict[str, float] = field(default_factory=dict)

    def getEnviron(self) -> Dict[str, str]:
        return dict(self.environ)

    def commandExists(self, name: str) -> bool:
        return bool(self.existing_commands.get(name, False))

    def pathExists(self, path: Path) -> bool:
        key: str = str(path)
        return key in self.path_contents or key in self.json_store or key in self.dir_listings

    def listDirNames(self, path: Path) -> List[str]:
        return list(self.dir_listings.get(str(path), []))

    def readText(self, path: Path) -> str:
        key: str = str(path)
        if key in self.path_contents:
            return self.path_contents[key]
        if key in self.json_store:
            return json.dumps(self.json_store[key])
        raise FileNotFoundError(key)

    def readJson(self, path: Path) -> Dict[str, Any]:
        key: str = str(path)
        if key in self.json_store:
            return dict(self.json_store[key])
        return json.loads(self.readText(path))

    def diskFreeBytes(self, mount: str = "/") -> int:
        del mount
        return int(self.free_bytes)

    def rebootRequired(self) -> bool:
        return bool(self.reboot_required_flag)

    def desktopUserName(self) -> str:
        return self.user_name

    def desktopUserHome(self) -> Path:
        return Path(self.environ["HOME"]) if "HOME" in self.environ else self.user_home

    def fileMtimeEpoch(self, path: Path) -> Optional[float]:
        return self.file_mtimes.get(str(path))

    def findFiles(self, roots: List[Path], pattern: str, max_depth: int = 3) -> List[Path]:
        if max_depth <= 0:
            return []
        found: set[Path] = set()
        for key in self.path_contents:
            if key in self.dir_listings:
                continue
            path_obj = Path(key)
            for root in roots:
                try:
                    rel = path_obj.relative_to(root)
                except ValueError:
                    continue
                if 1 <= len(rel.parts) <= max_depth and fnmatch.fnmatch(path_obj.name, pattern):
                    found.add(path_obj)
                    break
        return sorted(found)

    def _lookupQuery(self, argv: List[str]) -> CommandResult:
        key: str = " ".join(argv)
        if key in self.query_responses:
            return self.query_responses[key]
        for stored, result in self.query_responses.items():
            if key.startswith(stored) or stored in key:
                return result
        return CommandResult(True, 0, "", "")

    def query(
        self,
        description: str,
        argv: List[str],
        *,
        as_root: bool = False,
        as_user: bool = False,
    ) -> CommandResult:
        del as_root, as_user
        self._record("query", description, argv)
        return self._lookupQuery(argv)

    def execRoot(self, description: str, argv: List[str]) -> CommandResult:
        blocked = self._blockIfDryRun("exec_root", description, argv)
        if blocked is not None:
            return blocked
        self._record("exec_root", description, argv)
        return self._lookupQuery(argv)

    def execUser(self, description: str, argv: List[str]) -> CommandResult:
        blocked = self._blockIfDryRun("exec_user", description, argv)
        if blocked is not None:
            return blocked
        self._record("exec_user", description, argv)
        return self._lookupQuery(argv)

    def mutateJsonRoot(
        self,
        description: str,
        path: Path,
        mutator: Callable[[Dict[str, Any]], Dict[str, Any]],
    ) -> CommandResult:
        key: str = str(path)
        argv_desc: List[str] = ["mutate-json", key]
        blocked = self._blockIfDryRun("mutate_json", description, argv_desc)
        if blocked is not None:
            return blocked
        self._record("mutate_json", description, argv_desc)
        data = dict(self.json_store[key]) if key in self.json_store else json.loads(self.path_contents.get(key, "{}"))
        self.json_store[key] = mutator(data)
        return CommandResult(True, 0, "", "")
