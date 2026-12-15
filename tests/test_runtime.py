"""Tests for HostRuntime real & fake filesystem/privilege seams."""

from __future__ import annotations

import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mint_maintainer.runtime import (
    CommandResult,
    FakeHostRuntime,
    RealHostRuntime,
    _buildDesktopUserExecContext,
)


class TestHostRuntimeSeams(unittest.TestCase):
    def test_real_find_files_respects_max_depth(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "top.AppImage").write_text("", encoding="utf-8")
            (root / "a" / "b").mkdir(parents=True)
            (root / "a" / "b" / "d3.AppImage").write_text("", encoding="utf-8")
            (root / "a" / "b" / "c").mkdir()
            (root / "a" / "b" / "c" / "d4.AppImage").write_text("", encoding="utf-8")

            host = RealHostRuntime(dry_run=True)
            found = host.findFiles([root], "*.AppImage", max_depth=3)
            names = [p.name for p in found]
            self.assertEqual(names, ["d3.AppImage", "top.AppImage"])

    def test_fake_find_files_respects_max_depth(self) -> None:
        host = FakeHostRuntime(
            path_contents={
                "/home/u/Downloads/One.AppImage": "",
                "/home/u/Downloads/a/b/Three.AppImage": "",
                "/home/u/Downloads/a/b/c/Four.AppImage": "",
            }
        )
        found = host.findFiles([Path("/home/u/Downloads")], "*.AppImage", max_depth=3)
        self.assertEqual([p.name for p in found], ["One.AppImage", "Three.AppImage"])

    def test_real_dry_run_blocks_all_mutations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "info.json"
            target.write_text('{"comments": "before"}\n', encoding="utf-8")
            host = RealHostRuntime(dry_run=True)
            r1 = host.execRoot("root op", ["false"])
            r2 = host.execUser("user op", ["false"])
            r3 = host.mutateJsonRoot(
                "json op", target, lambda d: {**d, "comments": "after"}
            )
            self.assertTrue(r1.success and r2.success and r3.success)
            self.assertTrue(all(rec.dry_run_blocked for rec in host.getCommandLog()))
            self.assertEqual(json.loads(target.read_text(encoding="utf-8"))["comments"], "before")

    def test_real_mutate_json_root_preserves_mode_as_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "info.json"
            target.write_text('{"comments": "old"}\n', encoding="utf-8")
            os.chmod(target, 0o640)
            host = RealHostRuntime(dry_run=False)
            with mock.patch("os.geteuid", return_value=0), mock.patch("os.chown") as m_chown:
                res = host.mutateJsonRoot(
                    "annotate", target, lambda d: {**d, "comments": "new"}
                )
            self.assertTrue(res.success, res.stderr)
            self.assertEqual(m_chown.call_count, 1)
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o640)
            self.assertEqual(json.loads(target.read_text(encoding="utf-8"))["comments"], "new")

    def test_real_mutate_json_root_uses_sudo_helper_when_unprivileged(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "info.json"
            target.write_text('{"comments": "old"}\n', encoding="utf-8")
            host = RealHostRuntime(dry_run=False)
            with (
                mock.patch("os.geteuid", return_value=1000),
                mock.patch(
                    "mint_maintainer.runtime._runSubprocess",
                    return_value=CommandResult(True, 0, "", ""),
                ) as m_sub,
            ):
                res = host.mutateJsonRoot(
                    "annotate", target, lambda d: {**d, "comments": "new"}
                )
            self.assertTrue(res.success)
            self.assertEqual(m_sub.call_count, 1)
            called_argv = m_sub.call_args.args[0]
            self.assertEqual(called_argv[:3], ["sudo", "--", sys.executable])
            self.assertIn('"comments": "new"', m_sub.call_args.kwargs["input_text"])

    def test_desktop_user_exec_context_under_sudo(self) -> None:
        with (
            mock.patch("os.geteuid", return_value=0),
            mock.patch(
                "mint_maintainer.runtime.resolveDesktopUser",
                return_value=("marcus", 1000, 1000, Path("/home/marcus")),
            ),
            mock.patch("os.getgrouplist", return_value=[1000, 27]),
        ):
            uid, gid, extra_groups, env = _buildDesktopUserExecContext()
        self.assertEqual((uid, gid), (1000, 1000))
        self.assertEqual(extra_groups, [1000, 27])
        assert env is not None
        self.assertEqual(env["HOME"], "/home/marcus")
        self.assertEqual(env["USER"], "marcus")
        self.assertEqual(env["LOGNAME"], "marcus")


if __name__ == "__main__":
    unittest.main()
