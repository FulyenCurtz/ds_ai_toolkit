#!/usr/bin/env python3
"""Cross-platform stdlib Python CLI for installing, verifying, and removing the
DS AI Toolkit inside a target Git repository (PyCharm, VS Code, Copilot CLI).

Supports two modes:
  --mode overlay  (default) Installs `.github/` instructions + flat Agent Skills +
                  `.ds-toolkit/` and hides ONLY kit-owned paths in `.git/info/exclude`
                  (UTF-8 no-BOM), keeping company `.gitignore` and PR diffs untouched.
  --mode tracked  Installs `.github/copilot-instructions.md` and flat `.github/skills/`
                  directly into the repo for teams committing standardized AI config.

Safety guarantees:
  - Refuses BOTH git-tracked (in overlay mode) AND unmanaged untracked collisions (`exit 2`)
    unless `--force` is explicitly supplied.
  - Records SHA-256 hashes of every kit-installed file in `.ds-toolkit/.managed-manifest.json`.
  - `uninstall` deletes ONLY manifest-owned files whose SHA-256 still matches (preserving
    pre-existing files and any local teammate edits unless `--force` is supplied).

Standard library only (Python 3.9+).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

TOOLKIT_ROOT = Path(__file__).resolve().parent.parent

BEGIN_MARKER = "# BEGIN ds-ai-toolkit"
END_MARKER = "# END ds-ai-toolkit"
MANIFEST_REL = ".ds-toolkit/.managed-manifest.json"
NEG_KNOWLEDGE_REL = ".ds-toolkit/NEGATIVE_KNOWLEDGE.md"
INSTRUCTIONS_REL = ".github/copilot-instructions.md"

DAILY_SKILLS: Tuple[str, ...] = (
    "cold-audit",
    "hostile-check",
    "rollover",
)

OVERLAY_MANAGED_FILES: Tuple[Tuple[str, str, bool], ...] = (
    # (src_rel_in_toolkit, dst_rel_in_target_repo, preserve_if_exists)
    (".github/copilot-instructions.md", ".github/copilot-instructions.md", True),
    (".github/skills/cold-audit/SKILL.md", ".github/skills/cold-audit/SKILL.md", False),
    (".github/skills/hostile-check/SKILL.md", ".github/skills/hostile-check/SKILL.md", False),
    (".github/skills/rollover/SKILL.md", ".github/skills/rollover/SKILL.md", False),
    ("scripts/ds_context_pack.py", ".ds-toolkit/ds_context_pack.py", False),
    ("templates/NEGATIVE_KNOWLEDGE.md", ".ds-toolkit/NEGATIVE_KNOWLEDGE.md", True),
)

TRACKED_MANAGED_FILES: Tuple[Tuple[str, str, bool], ...] = (
    (".github/copilot-instructions.md", ".github/copilot-instructions.md", True),
    (".github/skills/cold-audit/SKILL.md", ".github/skills/cold-audit/SKILL.md", False),
    (".github/skills/hostile-check/SKILL.md", ".github/skills/hostile-check/SKILL.md", False),
    (".github/skills/rollover/SKILL.md", ".github/skills/rollover/SKILL.md", False),
    ("scripts/ds_context_pack.py", ".ds-toolkit/ds_context_pack.py", False),
)

# Exclude ONLY kit-owned paths in overlay mode — never blanket-exclude `.github/skills/`
# so pre-existing company or user skills remain completely untouched.
OVERLAY_EXCLUDE_ENTRIES: Tuple[str, ...] = (
    ".github/copilot-instructions.md",
    ".github/skills/cold-audit/",
    ".github/skills/hostile-check/",
    ".github/skills/rollover/",
    ".ds-toolkit/",
)

TRACKED_EXCLUDE_ENTRIES: Tuple[str, ...] = (".ds-toolkit/",)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def run_git(repo: Path, args: Sequence[str]) -> Tuple[int, str, str]:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(repo),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, proc.stdout, proc.stderr


def resolve_git_repo_and_exclude(target_repo: str) -> Tuple[Path, Path]:
    repo = Path(target_repo).resolve()
    if not repo.is_dir():
        raise RuntimeError(f"Target repository directory not found: {repo}")
    rc, out, _ = run_git(repo, ["rev-parse", "--is-inside-work-tree"])
    if rc != 0 or out.strip().lower() != "true":
        raise RuntimeError(f"Target is not a Git repository: {repo}")
    rc, rel, err = run_git(repo, ["rev-parse", "--git-path", "info/exclude"])
    if rc != 0 or not rel.strip():
        raise RuntimeError(f"Failed to resolve .git/info/exclude for {repo}: {err.strip()}")
    exclude_path = Path(rel.strip())
    if not exclude_path.is_absolute():
        exclude_path = repo / exclude_path
    return repo, exclude_path


def is_git_tracked(repo: Path, posix_rel: str) -> bool:
    rc, out, _ = run_git(repo, ["ls-files", "--", posix_rel])
    return rc == 0 and bool(out.strip())


def get_jetbrains_global_instructions_paths() -> List[Path]:
    raw_candidates: List[Path] = []
    local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app_data:
        raw_candidates.append(
            Path(local_app_data) / "github-copilot" / "intellij" / "global-copilot-instructions.md"
        )
    else:
        raw_candidates.append(
            Path.home() / "AppData" / "Local" / "github-copilot" / "intellij" / "global-copilot-instructions.md"
        )
    raw_candidates.append(
        Path.home() / ".config" / "github-copilot" / "intellij" / "global-copilot-instructions.md"
    )
    deduped: List[Path] = []
    seen = set()
    for cand in raw_candidates:
        key = str(cand).lower() if sys.platform == "win32" else str(cand)
        if key not in seen:
            seen.add(key)
            deduped.append(cand)
    return deduped


def read_exclude_without_block(exclude_file: Path) -> List[str]:
    if not exclude_file.is_file():
        return []
    raw = exclude_file.read_text(encoding="utf-8-sig", errors="replace")
    kept: List[str] = []
    in_block = False
    for line in raw.splitlines():
        stripped = line.strip()
        if stripped == BEGIN_MARKER:
            in_block = True
            continue
        if stripped == END_MARKER:
            in_block = False
            continue
        if not in_block:
            kept.append(line)
    while kept and kept[-1].strip() == "":
        kept.pop()
    return kept


def write_exclude_block(exclude_file: Path, entries: Sequence[str]) -> None:
    exclude_file.parent.mkdir(parents=True, exist_ok=True)
    kept = read_exclude_without_block(exclude_file)
    out_lines = list(kept)
    if entries:
        if out_lines:
            out_lines.append("")
        out_lines.append(BEGIN_MARKER)
        out_lines.extend(entries)
        out_lines.append(END_MARKER)
    text = ("\n".join(out_lines) + "\n") if out_lines else ""
    with exclude_file.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def load_manifest(repo: Path) -> Dict[str, Any]:
    mpath = repo / MANIFEST_REL
    empty: Dict[str, Any] = {"mode": "overlay", "owned": {}, "preexisting": {}}
    if not mpath.is_file():
        return empty
    try:
        data = json.loads(mpath.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {
                "mode": str(data.get("mode") or "overlay"),
                "owned": {
                    str(k): str(v)
                    for k, v in (data.get("owned") or {}).items()
                    if isinstance(v, str)
                },
                "preexisting": {
                    str(k): bool(v) for k, v in (data.get("preexisting") or {}).items()
                },
            }
    except Exception:
        pass
    return empty


def save_manifest(repo: Path, manifest: Dict[str, Any]) -> None:
    mpath = repo / MANIFEST_REL
    mpath.parent.mkdir(parents=True, exist_ok=True)
    with mpath.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(manifest, fh, indent=2, sort_keys=True)
        fh.write("\n")


def find_collisions(
    repo: Path,
    managed_files: Sequence[Tuple[str, str, bool]],
    manifest: Dict[str, Any],
    mode: str,
    force: bool,
) -> Tuple[List[str], List[str]]:
    """Return (tracked_collisions, unmanaged_untracked_collisions)."""
    owned: Dict[str, str] = manifest.get("owned", {})
    preexisting: Dict[str, bool] = manifest.get("preexisting", {})
    tracked_hits: List[str] = []
    untracked_hits: List[str] = []

    for _, dst_rel, preserve_if_exists in managed_files:
        dst_path = repo / dst_rel
        tracked = is_git_tracked(repo, dst_rel)
        if mode == "overlay" and tracked:
            tracked_hits.append(dst_rel)
            continue
        if not dst_path.exists():
            continue
        if preserve_if_exists and not force:
            # Preserved files (instructions, NEGATIVE_KNOWLEDGE) are never overwritten without --force.
            continue
        if dst_rel in owned:
            # Previously installed by this kit: allow clean update only if unmodified or --force.
            if not force and sha256_file(dst_path) != owned[dst_rel]:
                untracked_hits.append(f"{dst_rel} (locally modified)")
            continue
        if preexisting.get(dst_rel, False) and not force:
            untracked_hits.append(f"{dst_rel} (pre-existing unmanaged file)")
            continue
        if not force:
            untracked_hits.append(f"{dst_rel} (existing unmanaged file)")

    if mode == "overlay":
        if is_git_tracked(repo, ".ds-toolkit"):
            tracked_hits.append(".ds-toolkit/")
        for skill in DAILY_SKILLS:
            sdir = f".github/skills/{skill}"
            if is_git_tracked(repo, sdir) and f"{sdir}/SKILL.md" not in tracked_hits:
                tracked_hits.append(f"{sdir}/")

    return tracked_hits, untracked_hits


def run_verify(repo: Path, mode: Optional[str] = None) -> int:
    manifest = load_manifest(repo)
    eff_mode = mode or manifest.get("mode", "overlay")
    errors = 0

    exclude_entries = OVERLAY_EXCLUDE_ENTRIES if eff_mode == "overlay" else TRACKED_EXCLUDE_ENTRIES
    for entry in exclude_entries:
        probe = entry.rstrip("/")
        rc, _, _ = run_git(repo, ["check-ignore", "-q", "--", probe])
        if rc != 0:
            print(f"WARNING: NOT ignored by git: {probe}", file=sys.stderr)
            errors += 1

    inst_path = repo / INSTRUCTIONS_REL
    if not inst_path.is_file():
        print(f"WARNING: missing {INSTRUCTIONS_REL}", file=sys.stderr)
        errors += 1
    else:
        inst_lines = len(inst_path.read_text(encoding="utf-8-sig", errors="replace").splitlines())
        if inst_lines >= 60:
            print(
                f"WARNING: {INSTRUCTIONS_REL} has {inst_lines} lines (must be strictly < 60 lines).",
                file=sys.stderr,
            )
            errors += 1
        else:
            print(f"Line-cap check PASS: {INSTRUCTIONS_REL} = {inst_lines} / 60 lines.")

    skills_root = repo / ".github" / "skills"
    for skill in DAILY_SKILLS:
        skill_file = skills_root / skill / "SKILL.md"
        if not skill_file.is_file():
            print(f"WARNING: missing .github/skills/{skill}/SKILL.md", file=sys.stderr)
            errors += 1
    if skills_root.is_dir():
        for skill_md in skills_root.rglob("SKILL.md"):
            rel = skill_md.relative_to(skills_root)
            if len(rel.parts) != 2:
                print(
                    f"WARNING: Nested skill path silently ignored by Copilot CLI: .github/skills/{rel}",
                    file=sys.stderr,
                )
                errors += 1

    # Warn about duplicate always-on workspace instruction files
    extra_instructions: List[str] = []
    for candidate in ("AGENTS.md", "CLAUDE.md"):
        if (repo / candidate).is_file():
            extra_instructions.append(candidate)
    if extra_instructions:
        print(
            "WARNING: Additional always-on instruction file(s) detected: "
            + ", ".join(extra_instructions)
            + ". Duplicate instruction files cause additive double-loading of system tokens.",
            file=sys.stderr,
        )

    # Warn about unsupported .copilotignore or JetBrains .aiignore misconceptions
    if (repo / ".copilotignore").is_file():
        print(
            "WARNING: .copilotignore detected — GitHub Copilot does NOT natively parse .copilotignore. "
            "Use GitHub Copilot Content Exclusions and keep raw data outside the Git tree.",
            file=sys.stderr,
        )
    if (repo / ".aiignore").is_file():
        print(
            "WARNING: .aiignore detected — GitHub Copilot ignores JetBrains .aiignore files. "
            "Do not rely on .aiignore for Copilot DLP.",
            file=sys.stderr,
        )

    # Warn about JetBrains global Copilot instructions stacking on top
    jb_hits: List[str] = []
    for jb_path in get_jetbrains_global_instructions_paths():
        if jb_path.is_file():
            jb_lines = len(jb_path.read_text(encoding="utf-8-sig", errors="replace").splitlines())
            jb_hits.append(f"{jb_path.name} ({jb_lines} lines)")
    if jb_hits:
        print(
            "WARNING: JetBrains global Copilot instructions detected: "
            + ", ".join(jb_hits)
            + ". Verify Settings -> Tools -> GitHub Copilot so global rules do not stack onto workspace instructions.",
            file=sys.stderr,
        )

    if eff_mode == "overlay":
        rc, dirty, _ = run_git(
            repo,
            [
                "status",
                "--short",
                "--",
                ".github/copilot-instructions.md",
                ".github/skills/cold-audit/",
                ".github/skills/hostile-check/",
                ".github/skills/rollover/",
                ".ds-toolkit/",
            ],
        )
        if rc != 0 or dirty.strip():
            print(f"WARNING: Git status shows overlay paths:\n{dirty.strip()}", file=sys.stderr)
            errors += 1

    if errors > 0:
        print(f"Verification FAILED with {errors} issue(s).", file=sys.stderr)
        return 1

    print(
        f"Verification PASS (mode={eff_mode}, {len(DAILY_SKILLS)} flat Agent Skills, "
        "UTF-8 no-BOM .git/info/exclude)."
    )
    print(
        "Reminder: .git/info/exclude hides files from Git only — keep raw data/credentials "
        "outside the Git tree and enable GitHub Copilot Content Exclusions."
    )
    return 0


def cmd_install(args: argparse.Namespace) -> int:
    repo, exclude_file = resolve_git_repo_and_exclude(args.target_repo)
    mode = args.mode
    managed_files = OVERLAY_MANAGED_FILES if mode == "overlay" else TRACKED_MANAGED_FILES
    exclude_entries = OVERLAY_EXCLUDE_ENTRIES if mode == "overlay" else TRACKED_EXCLUDE_ENTRIES

    manifest = load_manifest(repo)
    tracked_hits, untracked_hits = find_collisions(repo, managed_files, manifest, mode, args.force)
    if tracked_hits:
        print(
            f"REFUSED: The following path(s) are ALREADY git-tracked in {repo}: "
            f"{', '.join(tracked_hits)}. Will not overwrite or exclude company-tracked files "
            "(use --mode tracked if standardizing committed .github/ config).",
            file=sys.stderr,
        )
        return 2
    if untracked_hits:
        print(
            f"REFUSED: Unmanaged or locally modified file(s) already exist at: "
            f"{', '.join(untracked_hits)}. Refusing to overwrite without --force.",
            file=sys.stderr,
        )
        return 2

    write_exclude_block(exclude_file, exclude_entries)

    owned: Dict[str, str] = manifest["owned"]
    preexisting: Dict[str, bool] = manifest["preexisting"]
    manifest["mode"] = mode

    copied = 0
    preserved = 0
    for src_rel, dst_rel, preserve_if_exists in managed_files:
        src_path = TOOLKIT_ROOT / src_rel
        dst_path = repo / dst_rel
        if not src_path.is_file():
            print(f"error: missing source file in toolkit: {src_path}", file=sys.stderr)
            return 1
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        already_there = dst_path.is_file()
        if already_there and dst_rel not in owned:
            if preserve_if_exists and not args.force:
                preexisting[dst_rel] = True
                preserved += 1
                continue
        if already_there and preserve_if_exists and not args.force:
            preserved += 1
            continue
        shutil.copy2(src_path, dst_path)
        owned[dst_rel] = sha256_file(dst_path)
        preexisting.pop(dst_rel, None)
        copied += 1

    save_manifest(repo, manifest)
    (repo / ".ds-toolkit" / "out").mkdir(parents=True, exist_ok=True)

    print(
        f"Installed ds_ai_toolkit into {repo} (mode={mode}, copied={copied}, "
        f"preserved={preserved}, skills={len(DAILY_SKILLS)})."
    )
    if args.verify:
        return run_verify(repo, mode=mode)
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    repo, _ = resolve_git_repo_and_exclude(args.target_repo)
    return run_verify(repo, mode=args.mode or None)


def cmd_uninstall(args: argparse.Namespace) -> int:
    repo, exclude_file = resolve_git_repo_and_exclude(args.target_repo)
    manifest_path = repo / MANIFEST_REL
    if not manifest_path.is_file():
        print(
            f"REFUSED: No toolkit manifest found at {MANIFEST_REL} in {repo}. "
            "Refusing to delete unmanaged files.",
            file=sys.stderr,
        )
        return 2

    manifest = load_manifest(repo)
    mode = manifest.get("mode", "overlay")
    owned: Dict[str, str] = manifest.get("owned", {})

    removed: List[str] = []
    preserved: List[str] = []

    for dst_rel, recorded_sha in list(owned.items()):
        dst_path = repo / dst_rel
        if not dst_path.is_file():
            owned.pop(dst_rel, None)
            continue
        if mode == "overlay" and is_git_tracked(repo, dst_rel):
            preserved.append(f"{dst_rel} (now git-tracked)")
            continue
        if dst_rel == NEG_KNOWLEDGE_REL and not args.purge_notes:
            preserved.append(f"{dst_rel} (notes preserved)")
            continue
        current_sha = sha256_file(dst_path)
        if current_sha != recorded_sha and not args.force:
            preserved.append(f"{dst_rel} (locally modified; pass --force to delete)")
            continue
        dst_path.unlink()
        owned.pop(dst_rel, None)
        removed.append(dst_rel)

    out_dir = repo / ".ds-toolkit" / "out"
    if out_dir.is_dir():
        shutil.rmtree(out_dir)

    tk_dir = repo / ".ds-toolkit"
    notes_present = (repo / NEG_KNOWLEDGE_REL).is_file()
    if args.purge_notes and not any(k.startswith(".ds-toolkit/") for k in owned):
        if tk_dir.is_dir():
            shutil.rmtree(tk_dir)
        notes_present = False
    else:
        if owned or notes_present:
            save_manifest(repo, manifest)
        else:
            if manifest_path.is_file():
                manifest_path.unlink()
            if tk_dir.is_dir() and not any(tk_dir.iterdir()):
                tk_dir.rmdir()

    # Keep exclude entries strictly for any still-untracked preserved paths so git status stays clean
    retained_entries: List[str] = []
    if tk_dir.is_dir() and not is_git_tracked(repo, ".ds-toolkit"):
        retained_entries.append(".ds-toolkit/")
    if mode == "overlay":
        if (repo / INSTRUCTIONS_REL).is_file() and not is_git_tracked(repo, INSTRUCTIONS_REL):
            retained_entries.append(INSTRUCTIONS_REL)
        for skill in DAILY_SKILLS:
            sfile = f".github/skills/{skill}/SKILL.md"
            if (repo / sfile).is_file() and not is_git_tracked(repo, sfile):
                retained_entries.append(f".github/skills/{skill}/")
    write_exclude_block(exclude_file, retained_entries)

    # Clean empty kit skill folders ONLY
    skills_root = repo / ".github" / "skills"
    for skill in DAILY_SKILLS:
        sdir = skills_root / skill
        if sdir.is_dir() and not any(sdir.iterdir()):
            sdir.rmdir()
    if skills_root.is_dir() and not any(skills_root.iterdir()):
        skills_root.rmdir()

    print(
        f"Uninstalled ds_ai_toolkit from {repo} (removed={len(removed)}, preserved={len(preserved)})."
    )
    if preserved:
        print("Preserved: " + "; ".join(preserved))
    return 0


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Stdlib Python CLI to install, verify, and safely uninstall ds_ai_toolkit."
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_inst = sub.add_parser("install", help="Install toolkit into a target Git repo")
    p_inst.add_argument("--target-repo", required=True, help="Path to target work Git repository")
    p_inst.add_argument(
        "--mode",
        choices=("overlay", "tracked"),
        default="overlay",
        help="overlay (.git/info/exclude, default) or tracked (standardize committed .github/ config)",
    )
    p_inst.add_argument("--verify", action="store_true", help="Run verification checks after install")
    p_inst.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing unmanaged or locally modified files",
    )

    p_ver = sub.add_parser("verify", help="Verify installed toolkit in a target Git repo")
    p_ver.add_argument("--target-repo", required=True, help="Path to target work Git repository")
    p_ver.add_argument("--mode", choices=("overlay", "tracked"), default="", help="Override detected mode")

    p_un = sub.add_parser("uninstall", help="Safely uninstall manifest-owned, unmodified toolkit files")
    p_un.add_argument("--target-repo", required=True, help="Path to target work Git repository")
    p_un.add_argument(
        "--purge-notes",
        action="store_true",
        help="Also delete .ds-toolkit/NEGATIVE_KNOWLEDGE.md",
    )
    p_un.add_argument(
        "--force",
        action="store_true",
        help="Also delete manifest-owned files that were locally edited",
    )

    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    try:
        if args.subcommand == "install":
            return cmd_install(args)
        if args.subcommand == "verify":
            return cmd_verify(args)
        if args.subcommand == "uninstall":
            return cmd_uninstall(args)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
