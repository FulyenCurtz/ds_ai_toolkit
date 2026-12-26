"""Stdlib unit tests for scripts/ds_context_pack.py.

Verifies:
  - Excluded non-allowlisted filenames (e.g., CSV with synthetic email) NEVER leak verbatim into packet
  - Full-packet DLP catches credentials (fail-closed exit 3) and redacts PII/paths
  - Explicit Audit Completeness status (COMPLETE vs. INCOMPLETE on dirty tree, missing eval-note,
    excluded .ipynb, or truncation)
  - Bidirectional test-tamper watch flags both removed assertions and added pytest.mark.skip / warn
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
PACK_SCRIPT = ROOT / "scripts" / "ds_context_pack.py"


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


class ContextPackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = Path(tempfile.mkdtemp(prefix="ds_context_pack_test_"))
        _run(["git", "init", "-b", "main"], self.tmpdir)
        _run(["git", "config", "user.name", "Test User"], self.tmpdir)
        _run(["git", "config", "user.email", "test@example.com"], self.tmpdir)
        (self.tmpdir / "src").mkdir()
        (self.tmpdir / "tests").mkdir()
        (self.tmpdir / "src" / "features.py").write_text("def feat(x):\n    return x\n", encoding="utf-8")
        (self.tmpdir / "tests" / "test_features.py").write_text(
            "def test_feat():\n    assert 1 == 1\n", encoding="utf-8"
        )
        _run(["git", "add", "."], self.tmpdir)
        _run(["git", "commit", "-m", "initial"], self.tmpdir)
        _run(["git", "checkout", "-b", "feat/update"], self.tmpdir)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmpdir, onerror=_force_remove_readonly)

    def test_excluded_filename_pii_never_leaks_and_requires_review(self) -> None:
        (self.tmpdir / "src" / "features.py").write_text("def feat(x):\n    return x * 2\n", encoding="utf-8")
        # Commit an excluded CSV whose filename contains a synthetic email address
        bad_csv = self.tmpdir / "customers_alice.smith@example.org.csv"
        bad_csv.write_text("id,val\n1,2\n", encoding="utf-8")
        _run(["git", "add", "."], self.tmpdir)
        _run(["git", "commit", "-m", "update feature and csv"], self.tmpdir)

        out_file = self.tmpdir / "packet.md"
        res = _run(
            [
                sys.executable,
                str(PACK_SCRIPT),
                "--repo",
                str(self.tmpdir),
                "--base",
                "main",
                "--intent",
                "Scale feature by 2",
                "--invariants",
                "grain=1 row per id",
                "--eval-note",
                "pytest: 1 passed, 0 failed",
                "--out",
                str(out_file),
            ],
            ROOT,
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        text = out_file.read_text(encoding="utf-8")
        self.assertNotIn("alice.smith@example.org", text)
        self.assertNotIn("customers_", text)
        self.assertIn("`.csv` (1)", text)
        self.assertIn("**Audit Completeness:** `INCOMPLETE", text)
        self.assertIn("excluded path(s) require separate review", text)

    def test_clean_packet_and_omitted_model_settings(self):
        out = self.tmpdir / ".ds-toolkit/out/audit_packet.md"
        (self.tmpdir / ".git/info/exclude").write_text(".ds-toolkit/\n")
        (self.tmpdir / "src/features.py").write_text("factor = 2\n")
        _run(["git", "commit", "-am", "change implementation"], self.tmpdir)
        args = [sys.executable, str(PACK_SCRIPT), "--repo", str(self.tmpdir),
                "--intent", "scale features", "--invariants", "keep all slices",
                "--eval-note", "pytest passed"]
        for extra, status in [([], "`COMPLETE`"), (["--base", "missing"], "`INCOMPLETE"),
                              (["--max-tokens", "200"], "`INCOMPLETE")]:
            res = _run(args + extra, ROOT)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("**Audit Completeness:** " + status, out.read_text(encoding="utf-8"))
        (self.tmpdir / "README.md").write_text("# updated readme\n", encoding="utf-8")
        (self.tmpdir / "uv.lock").write_text("# lockfile\n", encoding="utf-8")
        _run(["git", "add", "README.md", "uv.lock"], self.tmpdir)
        _run(["git", "commit", "-m", "update docs and lockfile"], self.tmpdir)
        self.assertEqual(_run(args, ROOT).returncode, 0)
        self.assertIn("**Audit Completeness:** `COMPLETE`", out.read_text(encoding="utf-8"))
        (self.tmpdir / "config").mkdir()
        (self.tmpdir / "config/model.yaml").write_text("priority_slices: []\n")
        _run(["git", "add", "config"], self.tmpdir)
        _run(["git", "commit", "-m", "change model config"], self.tmpdir)
        self.assertEqual(_run(args, ROOT).returncode, 0)
        text = out.read_text(encoding="utf-8")
        self.assertIn("**Audit Completeness:** `INCOMPLETE", text)
        self.assertIn("`.yaml` (1)", text)
        self.assertNotIn("priority_slices", text)

    def test_dirty_tree_and_missing_eval_note_mark_incomplete(self) -> None:
        (self.tmpdir / "src" / "features.py").write_text("def feat(x):\n    return x + 1\n", encoding="utf-8")
        _run(["git", "add", "src/features.py"], self.tmpdir)
        _run(["git", "commit", "-m", "commit feature"], self.tmpdir)
        # Uncommitted SQL file makes tree dirty
        (self.tmpdir / "uncommitted.sql").write_text("SELECT 1;\n", encoding="utf-8")

        out_file = self.tmpdir / "packet_dirty.md"
        res = _run(
            [
                sys.executable,
                str(PACK_SCRIPT),
                "--repo",
                str(self.tmpdir),
                "--base",
                "main",
                "--intent",
                "Add 1",
                "--out",
                str(out_file),
            ],
            ROOT,
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        text = out_file.read_text(encoding="utf-8")
        self.assertIn("**Audit Completeness:** `INCOMPLETE", text)
        self.assertIn("working tree dirty", text)
        self.assertIn("no --eval-note", text)

    def test_fail_closed_on_secret_and_tamper_watch_catches_skip(self) -> None:
        # 1. Tamper test file (remove assert and add pytest.mark.skip)
        (self.tmpdir / "tests" / "test_features.py").write_text(
            "import pytest\n@pytest.mark.skip(reason='flaky')\ndef test_feat():\n    pass\n",
            encoding="utf-8",
        )
        _run(["git", "add", "tests/test_features.py"], self.tmpdir)
        _run(["git", "commit", "-m", "weaken test"], self.tmpdir)

        out_file = self.tmpdir / "packet_tamper.md"
        res = _run(
            [
                sys.executable,
                str(PACK_SCRIPT),
                "--repo",
                str(self.tmpdir),
                "--base",
                "main",
                "--intent",
                "Refactor tests",
                "--eval-note",
                "pytest: 1 skipped",
                "--out",
                str(out_file),
            ],
            ROOT,
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        text = out_file.read_text(encoding="utf-8")
        self.assertIn("removed/edited: `assert 1 == 1`", text)
        self.assertIn("added bypass/weakening: `@pytest.mark.skip", text)

        # 2. Introduce high-confidence AWS key -> MUST fail closed with exit 3
        (self.tmpdir / "src" / "features.py").write_text(
            'KEY = "AKIA1234567890ABCDEF"\n', encoding="utf-8"
        )
        _run(["git", "add", "src/features.py"], self.tmpdir)
        _run(["git", "commit", "-m", "accidental key"], self.tmpdir)

        blocked_out = self.tmpdir / "blocked.md"
        res_sec = _run(
            [
                sys.executable,
                str(PACK_SCRIPT),
                "--repo",
                str(self.tmpdir),
                "--base",
                "main",
                "--intent",
                "Should fail closed",
                "--out",
                str(blocked_out),
            ],
            ROOT,
        )
        self.assertEqual(res_sec.returncode, 3, res_sec.stderr + res_sec.stdout)
        self.assertFalse(blocked_out.exists())

    def test_with_skill_loads_from_agents_or_claude_skill_dirs(self) -> None:
        (self.tmpdir / "src" / "features.py").write_text("def feat(x):\n    return x + 5\n", encoding="utf-8")
        _run(["git", "add", "src/features.py"], self.tmpdir)
        _run(["git", "commit", "-m", "add 5"], self.tmpdir)

        # Place a custom skill inside .claude/skills/ to verify cross-client skill lookup
        cskill = self.tmpdir / ".claude" / "skills" / "cold-audit" / "SKILL.md"
        cskill.parent.mkdir(parents=True, exist_ok=True)
        cskill.write_text("---\nname: cold-audit\n---\nCLAUDE_DIR_MARKER\n", encoding="utf-8")

        out_file = self.tmpdir / "packet_skill.md"
        res = _run(
            [
                sys.executable,
                str(PACK_SCRIPT),
                "--repo",
                str(self.tmpdir),
                "--base",
                "main",
                "--intent",
                "Add 5",
                "--eval-note",
                "pytest: 1 passed",
                "--with-skill",
                "cold-audit",
                "--out",
                str(out_file),
            ],
            ROOT,
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        packet = out_file.read_text(encoding="utf-8")
        self.assertIn("CLAUDE_DIR_MARKER", packet)
        self.assertIn("missing invariants", packet)
        self.assertLess(packet.index("**Audit Completeness:**"), packet.index("CLAUDE_DIR_MARKER"))


if __name__ == "__main__":
    unittest.main()
