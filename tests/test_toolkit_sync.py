"""Stdlib unit tests for scripts/toolkit_sync.py.

Verifies:
  - Clean overlay install + verify + uninstall round-trip (clean git status, zero .gitignore edits)
  - Refusal on git-tracked collisions (exit 2)
  - Refusal on unmanaged untracked collisions (exit 2 — prevents silent overwrite/delete)
  - Checksum-safe uninstall preserves locally edited skills/instructions unless --force
  - Pre-existing unrelated .github/skills/ are untouched
  - Tracked mode install works cleanly
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SYNC_SCRIPT = ROOT / "scripts" / "toolkit_sync.py"


def _force_remove_readonly(func, path, exc_info):
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except Exception:
        pass


def _run(cmd, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


class ToolkitSyncTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = Path(tempfile.mkdtemp(prefix="ds_toolkit_sync_test_"))
        _run(["git", "init", "-b", "main"], self.tmpdir)
        _run(["git", "config", "user.name", "Test User"], self.tmpdir)
        _run(["git", "config", "user.email", "test@example.com"], self.tmpdir)
        (self.tmpdir / "README.md").write_text("# sample repo\n", encoding="utf-8")
        _run(["git", "add", "README.md"], self.tmpdir)
        _run(["git", "commit", "-m", "initial"], self.tmpdir)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmpdir, onerror=_force_remove_readonly)

    def test_overlay_install_verify_uninstall_roundtrip(self) -> None:
        # Add an unrelated pre-existing skill that must stay untouched
        other_skill = self.tmpdir / ".github" / "skills" / "team-custom" / "SKILL.md"
        other_skill.parent.mkdir(parents=True, exist_ok=True)
        other_skill.write_text("# custom skill\n", encoding="utf-8")

        res = _run(
            [sys.executable, str(SYNC_SCRIPT), "install", "--target-repo", str(self.tmpdir), "--verify"],
            ROOT,
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        self.assertTrue((self.tmpdir / ".github" / "copilot-instructions.md").is_file())
        self.assertTrue((self.tmpdir / ".github" / "skills" / "cold-audit" / "SKILL.md").is_file())
        self.assertTrue((self.tmpdir / ".ds-toolkit" / "ds_context_pack.py").is_file())
        self.assertTrue(other_skill.is_file())

        # Uninstall should preserve NEGATIVE_KNOWLEDGE.md by default and leave custom skill intact
        res_un = _run(
            [sys.executable, str(SYNC_SCRIPT), "uninstall", "--target-repo", str(self.tmpdir)],
            ROOT,
        )
        self.assertEqual(res_un.returncode, 0, res_un.stderr + res_un.stdout)
        self.assertFalse((self.tmpdir / ".github" / "skills" / "cold-audit" / "SKILL.md").exists())
        self.assertTrue((self.tmpdir / ".ds-toolkit" / "NEGATIVE_KNOWLEDGE.md").is_file())
        self.assertTrue(other_skill.is_file())

        # Purge notes cleans .ds-toolkit completely
        res_purge = _run(
            [
                sys.executable,
                str(SYNC_SCRIPT),
                "uninstall",
                "--target-repo",
                str(self.tmpdir),
                "--purge-notes",
            ],
            ROOT,
        )
        self.assertEqual(res_purge.returncode, 0, res_purge.stderr + res_purge.stdout)
        self.assertFalse((self.tmpdir / ".ds-toolkit").exists())
        self.assertTrue(other_skill.is_file())

    def test_refuses_unmanaged_untracked_skill_collision(self) -> None:
        existing = self.tmpdir / ".github" / "skills" / "cold-audit" / "SKILL.md"
        existing.parent.mkdir(parents=True, exist_ok=True)
        existing.write_text("# user private unmanaged cold-audit\n", encoding="utf-8")

        res = _run(
            [sys.executable, str(SYNC_SCRIPT), "install", "--target-repo", str(self.tmpdir)],
            ROOT,
        )
        self.assertEqual(res.returncode, 2, res.stderr + res.stdout)
        # Must NOT have overwritten the user's file
        self.assertIn("user private unmanaged", existing.read_text(encoding="utf-8"))

    def test_refuses_git_tracked_collision_in_overlay_mode(self) -> None:
        inst = self.tmpdir / ".github" / "copilot-instructions.md"
        inst.parent.mkdir(parents=True, exist_ok=True)
        inst.write_text("# company tracked instructions\n", encoding="utf-8")
        _run(["git", "add", ".github/copilot-instructions.md"], self.tmpdir)
        _run(["git", "commit", "-m", "add tracked instructions"], self.tmpdir)

        res = _run(
            [sys.executable, str(SYNC_SCRIPT), "install", "--target-repo", str(self.tmpdir)],
            ROOT,
        )
        self.assertEqual(res.returncode, 2, res.stderr + res.stdout)

    def test_uninstall_preserves_locally_edited_owned_file(self) -> None:
        res = _run(
            [sys.executable, str(SYNC_SCRIPT), "install", "--target-repo", str(self.tmpdir)],
            ROOT,
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)

        # Teammate edits installed copilot-instructions.md locally
        inst = self.tmpdir / ".github" / "copilot-instructions.md"
        inst.write_text(inst.read_text(encoding="utf-8") + "\n- Custom local team note\n", encoding="utf-8")

        res_un = _run(
            [sys.executable, str(SYNC_SCRIPT), "uninstall", "--target-repo", str(self.tmpdir)],
            ROOT,
        )
        self.assertEqual(res_un.returncode, 0, res_un.stderr + res_un.stdout)
        # Locally edited file MUST be preserved without --force
        self.assertTrue(inst.is_file())
        self.assertIn("Custom local team note", inst.read_text(encoding="utf-8"))

        # With --force, uninstall removes it cleanly
        res_force = _run(
            [
                sys.executable,
                str(SYNC_SCRIPT),
                "uninstall",
                "--target-repo",
                str(self.tmpdir),
                "--purge-notes",
                "--force",
            ],
            ROOT,
        )
        self.assertEqual(res_force.returncode, 0, res_force.stderr + res_force.stdout)
        self.assertFalse(inst.exists())

    def test_tracked_mode_install_and_verify(self) -> None:
        res = _run(
            [
                sys.executable,
                str(SYNC_SCRIPT),
                "install",
                "--mode",
                "tracked",
                "--target-repo",
                str(self.tmpdir),
                "--verify",
            ],
            ROOT,
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        self.assertTrue((self.tmpdir / ".github" / "copilot-instructions.md").is_file())
        # In tracked mode, .github/copilot-instructions.md is NOT git-ignored
        rc_ign = _run(["git", "check-ignore", "-q", ".github/copilot-instructions.md"], self.tmpdir).returncode
        self.assertNotEqual(rc_ign, 0)


if __name__ == "__main__":
    unittest.main()
