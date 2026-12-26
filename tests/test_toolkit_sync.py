"""Stdlib unit tests for scripts/toolkit_sync.py.

Verifies:
  - Clean overlay install (`AGENTS.md` + `.agents/skills/`) + verify + uninstall round-trip
  - Refusal on git-tracked collisions (exit 2)
  - Refusal on unmanaged untracked collisions (exit 2)
  - Refusal on double-loading conflicts (coexisting `.github/copilot-instructions.md` or
    duplicate skills across `.agents/skills`, `.claude/skills`, `.github/skills`)
  - Claude Code preset (`--client claude --claude-bridge`) writes `.claude/skills/` + 1-line `@AGENTS.md`
  - Checksum-safe uninstall preserves locally edited skills/instructions unless --force
  - Pre-existing unrelated skills remain untouched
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
        other_skill = self.tmpdir / ".agents" / "skills" / "team-custom" / "SKILL.md"
        other_skill.parent.mkdir(parents=True, exist_ok=True)
        other_skill.write_text("# custom skill\n", encoding="utf-8")

        res = _run(
            [sys.executable, str(SYNC_SCRIPT), "install", "--target-repo", str(self.tmpdir), "--verify"],
            ROOT,
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        self.assertTrue((self.tmpdir / "AGENTS.md").is_file())
        self.assertTrue((self.tmpdir / ".agents" / "skills" / "cold-audit" / "SKILL.md").is_file())
        self.assertTrue((self.tmpdir / ".ds-toolkit" / "ds_context_pack.py").is_file())
        self.assertTrue(other_skill.is_file())

        res_un = _run(
            [sys.executable, str(SYNC_SCRIPT), "uninstall", "--target-repo", str(self.tmpdir)],
            ROOT,
        )
        self.assertEqual(res_un.returncode, 0, res_un.stderr + res_un.stdout)
        self.assertFalse((self.tmpdir / ".agents" / "skills" / "cold-audit" / "SKILL.md").exists())
        self.assertTrue((self.tmpdir / ".ds-toolkit" / "NEGATIVE_KNOWLEDGE.md").is_file())
        self.assertTrue(other_skill.is_file())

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

    def test_claude_client_with_one_line_bridge(self) -> None:
        res = _run(
            [
                sys.executable,
                str(SYNC_SCRIPT),
                "install",
                "--client",
                "claude",
                "--claude-bridge",
                "--target-repo",
                str(self.tmpdir),
                "--verify",
            ],
            ROOT,
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        self.assertTrue((self.tmpdir / "AGENTS.md").is_file())
        self.assertEqual((self.tmpdir / "CLAUDE.md").read_text(encoding="utf-8").strip(), "@AGENTS.md")
        self.assertTrue((self.tmpdir / ".claude" / "skills" / "cold-audit" / "SKILL.md").is_file())
        self.assertFalse((self.tmpdir / ".agents").exists())

        # Corrupting CLAUDE.md with full duplicate instructions MUST fail verify
        (self.tmpdir / "CLAUDE.md").write_text("# Duplicate full rules\n", encoding="utf-8")
        res_bad = _run(
            [sys.executable, str(SYNC_SCRIPT), "verify", "--target-repo", str(self.tmpdir)],
            ROOT,
        )
        self.assertEqual(res_bad.returncode, 1, res_bad.stderr + res_bad.stdout)

    def test_refuses_double_loading_copilot_instructions_conflict(self) -> None:
        legacy = self.tmpdir / ".github" / "copilot-instructions.md"
        legacy.parent.mkdir(parents=True, exist_ok=True)
        legacy.write_text("# legacy copilot instructions\n", encoding="utf-8")

        res = _run(
            [sys.executable, str(SYNC_SCRIPT), "install", "--target-repo", str(self.tmpdir)],
            ROOT,
        )
        self.assertEqual(res.returncode, 2, res.stderr + res.stdout)
        self.assertIn("double-load", res.stderr.lower())

    def test_refuses_duplicate_skill_across_directories(self) -> None:
        existing_gh = self.tmpdir / ".github" / "skills" / "cold-audit" / "SKILL.md"
        existing_gh.parent.mkdir(parents=True, exist_ok=True)
        existing_gh.write_text("# old github skill\n", encoding="utf-8")

        # Trying to install into .agents/skills/ when .github/skills/cold-audit exists MUST refuse
        res = _run(
            [sys.executable, str(SYNC_SCRIPT), "install", "--target-repo", str(self.tmpdir)],
            ROOT,
        )
        self.assertEqual(res.returncode, 2, res.stderr + res.stdout)
        self.assertIn("duplicate", res.stderr.lower())

    def test_refuses_unmanaged_untracked_skill_collision(self) -> None:
        existing = self.tmpdir / ".agents" / "skills" / "cold-audit" / "SKILL.md"
        existing.parent.mkdir(parents=True, exist_ok=True)
        existing.write_text("# user private unmanaged cold-audit\n", encoding="utf-8")

        res = _run(
            [sys.executable, str(SYNC_SCRIPT), "install", "--target-repo", str(self.tmpdir)],
            ROOT,
        )
        self.assertEqual(res.returncode, 2, res.stderr + res.stdout)
        self.assertIn("user private unmanaged", existing.read_text(encoding="utf-8"))

    def test_refuses_git_tracked_collision_in_overlay_mode(self) -> None:
        inst = self.tmpdir / "AGENTS.md"
        inst.write_text("# company tracked instructions\n", encoding="utf-8")
        _run(["git", "add", "AGENTS.md"], self.tmpdir)
        _run(["git", "commit", "-m", "add tracked AGENTS.md"], self.tmpdir)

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

        inst = self.tmpdir / "AGENTS.md"
        inst.write_text(inst.read_text(encoding="utf-8") + "\n- Custom local team note\n", encoding="utf-8")

        res_un = _run(
            [sys.executable, str(SYNC_SCRIPT), "uninstall", "--target-repo", str(self.tmpdir)],
            ROOT,
        )
        self.assertEqual(res_un.returncode, 0, res_un.stderr + res_un.stdout)
        self.assertTrue(inst.is_file())
        self.assertIn("Custom local team note", inst.read_text(encoding="utf-8"))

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

    def test_cleanup_keeps_unowned_files_even_on_purge(self):
        args = ["--target-repo", str(self.tmpdir)]
        self.assertEqual(_run([sys.executable, str(SYNC_SCRIPT), "install", *args], ROOT).returncode, 0)
        for rel in ("out/notes.md", "scratch.md"):
            (self.tmpdir / ".ds-toolkit" / rel).write_text("user content")
        result = _run([sys.executable, str(SYNC_SCRIPT), "uninstall", *args, "--purge-notes", "--force"], ROOT)
        self.assertEqual(result.returncode, 0, result.stderr)
        for rel in ("out/notes.md", "scratch.md"):
            self.assertEqual((self.tmpdir / ".ds-toolkit" / rel).read_text(), "user content")
        self.assertEqual(_run(["git", "status", "--porcelain"], self.tmpdir).stdout, "")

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
        self.assertTrue((self.tmpdir / "AGENTS.md").is_file())
        rc_ign = _run(["git", "check-ignore", "-q", "AGENTS.md"], self.tmpdir).returncode
        self.assertNotEqual(rc_ign, 0)
        _run(["git", "add", "."], self.tmpdir)
        _run(["git", "commit", "-m", "shared toolkit"], self.tmpdir)
        clone = self.tmpdir / "fresh"
        result = _run(["git", "clone", "--quiet", str(self.tmpdir), str(clone)], ROOT)
        self.assertEqual(result.returncode, 0, result.stderr)
        helper = clone / ".ds-toolkit/ds_context_pack.py"
        self.assertFalse(helper.exists())
        for command in ("bootstrap", "bootstrap", "verify", "uninstall"):
            result = _run([sys.executable, str(SYNC_SCRIPT), command, "--target-repo", str(clone)], ROOT)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(helper.is_file(), command != "uninstall")
            self.assertEqual(_run(["git", "status", "--porcelain"], clone).stdout, "")
        self.assertIn("allow_implicit_invocation: false",
                      (clone / ".agents/skills/cold-audit/agents/openai.yaml").read_text())


if __name__ == "__main__":
    unittest.main()
