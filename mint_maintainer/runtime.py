"""HostRuntime seam: all OS queries and mutations pass through here."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Protocol, Tuple

from mint_maintainer.model import CommandRecord
from mint_maintainer.utils import resolveDesktopUser


@dataclass
class CommandResult:
    success: bool
    exit_code: int
    stdout: str
    stderr: str


class HostRuntime(Protocol):
    """Small public interface chapters depend on (deep module boundary)."""

    dry_run: bool

    def commandExists(self, name: str) -> bool:
        ...

    def query(
        self,
        description: str,
        argv: List[str],
        *,
        as_root: bool = False,
        as_user: bool = False,
    ) -> CommandResult:
        ...

    def execRoot(self, description: str, argv: List[str]) -> CommandResult:
        ...

    def execUser(self, description: str, argv: List[str]) -> CommandResult:
        ...

    def mutateJsonRoot(
        self,
        description: str,
        path: Path,
        mutator: Any,
    ) -> CommandResult:
        ...

    def diskFreeBytes(self, mount: str = "/") -> int:
        ...

    def pathExists(self, path: Path) -> bool:
        ...

    def listDirNames(self, path: Path) -> List[str]:
        ...

    def readText(self, path: Path) -> str:
        ...

    def readJson(self, path: Path) -> Dict[str, Any]:
        ...

    def getEnviron(self) -> Dict[str, str]:
        ...

    def getCommandLog(self) -> List[CommandRecord]:
        ...

    def rebootRequired(self) -> bool:
        ...


def _runSubprocess(
    argv: List[str],
    *,
    user_uid: Optional[int] = None,
    user_gid: Optional[int] = None,
    env: Optional[Dict[str, str]] = None,
) -> CommandResult:
    kwargs: Dict[str, Any] = {
        "args": argv,
        "capture_output": True,
        "text": True,
    }
    if env is not None:
        kwargs["env"] = env
    # subprocess user= requires Python 3.9+; Mint 22 has 3.12.
    if user_uid is not None:
        kwargs["user"] = user_uid
        if user_gid is not None:
            kwargs["group"] = user_gid
    try:
        completed = subprocess.run(**kwargs)
        return CommandResult(
            success=(completed.returncode == 0),
            exit_code=completed.returncode,
            stdout=completed.stdout or "",
            stderr=completed.stderr or "",
        )
    except FileNotFoundError as exc:
        return CommandResult(
            success=False,
            exit_code=127,
            stdout="",
            stderr=str(exc),
        )
    except PermissionError as exc:
        return CommandResult(
            success=False,
            exit_code=126,
            stdout="",
            stderr=str(exc),
        )


@dataclass
class RealHostRuntime:
    """Live host adapter. Mutations honor dry_run by becoming no-ops."""

    dry_run: bool = False
    _log: List[CommandRecord] = field(default_factory=list)

    def getCommandLog(self) -> List[CommandRecord]:
        return list(self._log)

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
            return sorted(
                [entry.name for entry in path.iterdir()],
                reverse=True,
            )
        except PermissionError:
            # Fall back to root listing via query when needed by callers.
            return []

    def readText(self, path: Path) -> str:
        return path.read_text(encoding="utf-8")

    def readJson(self, path: Path) -> Dict[str, Any]:
        return json.loads(self.readText(path))

    def diskFreeBytes(self, mount: str = "/") -> int:
        usage = shutil.disk_usage(mount)
        return int(usage.free)

    def rebootRequired(self) -> bool:
        return Path("/var/run/reboot-required").exists()

    def _record(
        self,
        kind: str,
        description: str,
        argv: List[str],
        dry_run_blocked: bool = False,
    ) -> None:
        self._log.append(
            CommandRecord(
                kind=kind,
                argv=list(argv),
                description=description,
                dry_run_blocked=dry_run_blocked,
            )
        )

    def query(
        self,
        description: str,
        argv: List[str],
        *,
        as_root: bool = False,
        as_user: bool = False,
    ) -> CommandResult:
        effective: List[str] = list(argv)
        user_uid: Optional[int] = None
        user_gid: Optional[int] = None
        if as_root and os.geteuid() != 0:
            effective = ["sudo", "--"] + effective
        elif as_user:
            _name, uid, gid, _home = resolveDesktopUser()
            if os.geteuid() == 0 and uid != 0:
                user_uid = uid
                user_gid = gid
        self._record("query", description, effective)
        return _runSubprocess(
            effective,
            user_uid=user_uid,
            user_gid=user_gid,
        )

    def execRoot(self, description: str, argv: List[str]) -> CommandResult:
        effective: List[str] = list(argv)
        if os.geteuid() != 0:
            effective = ["sudo", "--"] + effective
        if self.dry_run:
            self._record(
                "exec_root",
                description,
                effective,
                dry_run_blocked=True,
            )
            return CommandResult(
                success=True,
                exit_code=0,
                stdout="",
                stderr="dry-run: mutation blocked",
            )
        self._record("exec_root", description, effective)
        return _runSubprocess(effective)

    def execUser(self, description: str, argv: List[str]) -> CommandResult:
        _name, uid, gid, _home = resolveDesktopUser()
        user_uid: Optional[int] = None
        user_gid: Optional[int] = None
        if os.geteuid() == 0 and uid != 0:
            user_uid = uid
            user_gid = gid
        if self.dry_run:
            self._record(
                "exec_user",
                description,
                list(argv),
                dry_run_blocked=True,
            )
            return CommandResult(
                success=True,
                exit_code=0,
                stdout="",
                stderr="dry-run: mutation blocked",
            )
        self._record("exec_user", description, list(argv))
        return _runSubprocess(argv, user_uid=user_uid, user_gid=user_gid)

    def mutateJsonRoot(
        self,
        description: str,
        path: Path,
        mutator: Any,
    ) -> CommandResult:
        """
        Atomically update a root-owned JSON file.

        mutator(data: dict) -> dict  (must return the new document)
        """
        argv_desc: List[str] = ["mutate-json", str(path)]
        if self.dry_run:
            self._record(
                "mutate_json",
                description,
                argv_desc,
                dry_run_blocked=True,
            )
            return CommandResult(
                success=True,
                exit_code=0,
                stdout="",
                stderr="dry-run: mutation blocked",
            )

        self._record("mutate_json", description, argv_desc)
        try:
            original_stat = path.stat()
            data: Dict[str, Any] = json.loads(
                path.read_text(encoding="utf-8")
            )
            updated: Dict[str, Any] = mutator(data)
            payload: str = json.dumps(updated, indent=2, ensure_ascii=False)
            payload += "\n"

            tmp_dir: str = str(path.parent)
            fd, tmp_name = tempfile.mkstemp(
                prefix=path.name + ".",
                suffix=".tmp",
                dir=tmp_dir,
            )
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

            return CommandResult(
                success=True,
                exit_code=0,
                stdout="",
                stderr="",
            )
        except Exception as exc:
            return CommandResult(
                success=False,
                exit_code=1,
                stdout="",
                stderr=str(exc),
            )


@dataclass
class FakeHostRuntime:
    """In-memory host for behavioral tests (no live OS mutation)."""

    dry_run: bool = False
    free_bytes: int = 50 * 1024 * 1024 * 1024
    reboot_required_flag: bool = False
    environ: Dict[str, str] = field(default_factory=dict)
    existing_commands: Dict[str, bool] = field(default_factory=dict)
    path_contents: Dict[str, str] = field(default_factory=dict)
    dir_listings: Dict[str, List[str]] = field(default_factory=dict)
    query_responses: Dict[str, CommandResult] = field(default_factory=dict)
    _log: List[CommandRecord] = field(default_factory=list)
    json_store: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    def getCommandLog(self) -> List[CommandRecord]:
        return list(self._log)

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
        return int(self.free_bytes)

    def rebootRequired(self) -> bool:
        return bool(self.reboot_required_flag)

    def _record(
        self,
        kind: str,
        description: str,
        argv: List[str],
        dry_run_blocked: bool = False,
    ) -> None:
        self._log.append(
            CommandRecord(
                kind=kind,
                argv=list(argv),
                description=description,
                dry_run_blocked=dry_run_blocked,
            )
        )

    def _lookupQuery(self, argv: List[str]) -> CommandResult:
        key: str = " ".join(argv)
        if key in self.query_responses:
            return self.query_responses[key]
        # Prefix match for flexibility in tests.
        for stored, result in self.query_responses.items():
            if key.startswith(stored) or stored in key:
                return result
        return CommandResult(
            success=True,
            exit_code=0,
            stdout="",
            stderr="",
        )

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
        if self.dry_run:
            self._record(
                "exec_root",
                description,
                argv,
                dry_run_blocked=True,
            )
            return CommandResult(True, 0, "", "dry-run: mutation blocked")
        self._record("exec_root", description, argv)
        return self._lookupQuery(argv)

    def execUser(self, description: str, argv: List[str]) -> CommandResult:
        if self.dry_run:
            self._record(
                "exec_user",
                description,
                argv,
                dry_run_blocked=True,
            )
            return CommandResult(True, 0, "", "dry-run: mutation blocked")
        self._record("exec_user", description, argv)
        return self._lookupQuery(argv)

    def mutateJsonRoot(
        self,
        description: str,
        path: Path,
        mutator: Any,
    ) -> CommandResult:
        key: str = str(path)
        argv_desc: List[str] = ["mutate-json", key]
        if self.dry_run:
            self._record(
                "mutate_json",
                description,
                argv_desc,
                dry_run_blocked=True,
            )
            return CommandResult(True, 0, "", "dry-run: mutation blocked")
        self._record("mutate_json", description, argv_desc)
        data: Dict[str, Any]
        if key in self.json_store:
            data = dict(self.json_store[key])
        else:
            data = json.loads(self.path_contents.get(key, "{}"))
        self.json_store[key] = mutator(data)
        return CommandResult(True, 0, "", "")
