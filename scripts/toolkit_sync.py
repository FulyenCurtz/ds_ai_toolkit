#!/usr/bin/env python3
"""Cross-platform stdlib Python CLI for installing, verifying, and safely removing
`ds_ai_toolkit` inside a target Git repository across PyCharm, VS Code, GitHub Copilot,
OpenAI Codex, and Anthropic Claude Code with local conflict checks.

Canonical cross-tool layout:
  - Always-on instructions: root `AGENTS.md` (<60 lines; native in Copilot, Codex, and
    Claude Code v2.1.277+). Optional `--claude-bridge` writes a strictly 1-line `CLAUDE.md`
    containing `@AGENTS.md` for older Claude Code builds (<2.1.277).
  - Flat Agent Skills: installed into ONE directory only (never duplicated across dirs):
      --client auto | copilot | codex  -> .agents/skills/<name>/SKILL.md  (default)
      --client claude                  -> .claude/skills/<name>/SKILL.md
      --client copilot-legacy          -> .github/skills/<name>/SKILL.md

Modes:
  --mode overlay  (default) Hides ONLY kit-owned paths in `.git/info/exclude` (UTF-8 no-BOM).
  bootstrap       Installs the ignored audit helper on a fresh standardized clone.
  --mode tracked  Installs `AGENTS.md` and skills directly for teams committing shared config.

Safety guarantees:
  - Refuses BOTH git-tracked (in overlay mode) AND unmanaged untracked collisions (`exit 2`).
  - Refuses double-loading conflicts (coexisting `.github/copilot-instructions.md` or duplicate
    skill names across `.agents/skills`, `.claude/skills`, `.github/skills`).
  - Records SHA-256 hashes of every installed file in `.ds-toolkit/.managed-manifest.json`;
    `uninstall` deletes ONLY manifest-owned files whose SHA-256 still matches unless `--force`.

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
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

TOOLKIT_ROOT = Path(__file__).resolve().parent.parent

BEGIN_MARKER = "# BEGIN ds-ai-toolkit"
END_MARKER = "# END ds-ai-toolkit"
MANIFEST_REL = ".ds-toolkit/.managed-manifest.json"
NEG_KNOWLEDGE_REL = ".ds-toolkit/NEGATIVE_KNOWLEDGE.md"
INSTRUCTIONS_REL = "AGENTS.md"
CLAUDE_BRIDGE_REL = "CLAUDE.md"
CLAUDE_BRIDGE_CONTENT = "@AGENTS.md\n"
LEGACY_COPILOT_INSTRUCTIONS_REL = ".github/copilot-instructions.md"

ALL_SKILL_DIRS: Tuple[str, ...] = (
    ".agents/skills",
    ".claude/skills",
    ".github/skills",
)

CLIENT_TO_SKILL_DIR: Dict[str, str] = {
    "auto": ".agents/skills",
    "copilot": ".agents/skills",
    "codex": ".agents/skills",
    "claude": ".claude/skills",
    "copilot-legacy": ".github/skills",
}

DAILY_SKILLS: Tuple[str, ...] = (
    "cold-audit",
    "hostile-check",
    "rollover",
)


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


def get_managed_files(
    mode: str, skills_dir: str
) -> List[Tuple[str, str, bool]]:
    """Return list of (src_rel_in_toolkit, dst_rel_in_target_repo, preserve_if_exists)."""
    files: List[Tuple[str, str, bool]] = [
        (INSTRUCTIONS_REL, INSTRUCTIONS_REL, True),
    ]
    for skill in DAILY_SKILLS:
        files.append((f".agents/skills/{skill}/SKILL.md", f"{skills_dir}/{skill}/SKILL.md", False))
        if skills_dir == ".agents/skills":
            policy = f"{skills_dir}/{skill}/agents/openai.yaml"
            files.append((policy, policy, False))
    files.append(("scripts/ds_context_pack.py", ".ds-toolkit/ds_context_pack.py", False))
    if mode == "overlay":
        files.append(("templates/NEGATIVE_KNOWLEDGE.md", NEG_KNOWLEDGE_REL, True))
    return files


def get_exclude_entries(mode: str, skills_dir: str, claude_bridge: bool) -> List[str]:
    if mode == "tracked":
        return [".ds-toolkit/"]
    entries = [INSTRUCTIONS_REL]
    if claude_bridge:
        entries.append(CLAUDE_BRIDGE_REL)
    for skill in DAILY_SKILLS:
        entries.append(f"{skills_dir}/{skill}/")
    entries.append(".ds-toolkit/")
    return entries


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
    empty: Dict[str, Any] = {
        "mode": "overlay",
        "skills_dir": ".agents/skills",
        "claude_bridge": False,
        "owned": {},
        "preexisting": {},
    }
    if not mpath.is_file():
        return empty
    try:
        data = json.loads(mpath.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {
                "mode": str(data.get("mode") or "overlay"),
                "skills_dir": str(data.get("skills_dir") or ".agents/skills"),
                "claude_bridge": bool(data.get("claude_bridge", False)),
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


def find_duplicate_skills_across_dirs(repo: Path) -> Dict[str, List[str]]:
    """Return {skill_name: [rel_path, ...]} for any skill appearing in >1 skill directory."""
    locations: Dict[str, List[str]] = defaultdict(list)
    for sdir in ALL_SKILL_DIRS:
        root = repo / sdir
        if not root.is_dir():
            continue
        for skill_md in root.rglob("SKILL.md"):
            rel = skill_md.relative_to(root)
            skill_name = rel.parts[0] if len(rel.parts) >= 2 else skill_md.parent.name
            locations[skill_name].append(f"{sdir}/{rel.as_posix()}")
    return {k: sorted(v) for k, v in locations.items() if len(v) > 1}


def find_collisions(
    repo: Path,
    managed_files: Sequence[Tuple[str, str, bool]],
    manifest: Dict[str, Any],
    mode: str,
    skills_dir: str,
    claude_bridge: bool,
    force: bool,
) -> Tuple[List[str], List[str], List[str]]:
    """Return (tracked_collisions, unmanaged_untracked_collisions, double_load_conflicts)."""
    owned: Dict[str, str] = manifest.get("owned", {})
    preexisting: Dict[str, bool] = manifest.get("preexisting", {})
    tracked_hits: List[str] = []
    untracked_hits: List[str] = []
    conflict_hits: List[str] = []

    # Check instruction double-loading conflicts
    if not force and (repo / LEGACY_COPILOT_INSTRUCTIONS_REL).is_file():
        conflict_hits.append(
            f"{LEGACY_COPILOT_INSTRUCTIONS_REL} already exists (would double-load alongside AGENTS.md in Copilot)"
        )

    # Check skill duplication across other skill directories
    if not force:
        for other_dir in ALL_SKILL_DIRS:
            if other_dir == skills_dir:
                continue
            for skill in DAILY_SKILLS:
                other_skill = repo / other_dir / skill / "SKILL.md"
                if other_skill.is_file():
                    conflict_hits.append(
                        f"{other_dir}/{skill}/SKILL.md already exists (installing into {skills_dir}/ would duplicate skills)"
                    )

    check_paths: List[Tuple[str, bool]] = [(dst_rel, pres) for _, dst_rel, pres in managed_files]
    if claude_bridge:
        check_paths.append((CLAUDE_BRIDGE_REL, False))

    for dst_rel, preserve_if_exists in check_paths:
        dst_path = repo / dst_rel
        tracked = is_git_tracked(repo, dst_rel)
        if mode == "overlay" and tracked:
            tracked_hits.append(dst_rel)
            continue
        if not dst_path.exists():
            continue
        if preserve_if_exists and not force:
            continue
        if dst_rel in owned:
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
            sdir = f"{skills_dir}/{skill}"
            if is_git_tracked(repo, sdir) and f"{sdir}/SKILL.md" not in tracked_hits:
                tracked_hits.append(f"{sdir}/")

    return tracked_hits, untracked_hits, conflict_hits


def run_verify(repo: Path, mode: Optional[str] = None, skills_dir: Optional[str] = None) -> int:
    manifest = load_manifest(repo)
    eff_mode = mode or manifest.get("mode", "overlay")
    eff_skills_dir = skills_dir or manifest.get("skills_dir", ".agents/skills")
    eff_bridge = bool(manifest.get("claude_bridge", False))
    errors = 0

    exclude_entries = get_exclude_entries(eff_mode, eff_skills_dir, eff_bridge)
    for entry in exclude_entries:
        probe = entry.rstrip("/")
        rc, _, _ = run_git(repo, ["check-ignore", "-q", "--", probe])
        if rc != 0:
            print(f"WARNING: NOT ignored by git: {probe}", file=sys.stderr)
            errors += 1

    if not (repo / ".ds-toolkit/ds_context_pack.py").is_file():
        print("WARNING: missing local audit helper. Run bootstrap on a fresh tracked clone.", file=sys.stderr)
        errors += 1

    inst_path = repo / INSTRUCTIONS_REL
    if not inst_path.is_file():
        print(f"WARNING: missing canonical {INSTRUCTIONS_REL}", file=sys.stderr)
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

    # Fail on double-loading instruction conflicts
    if (repo / LEGACY_COPILOT_INSTRUCTIONS_REL).is_file():
        print(
            f"WARNING: Double-loading conflict — {LEGACY_COPILOT_INSTRUCTIONS_REL} coexists alongside "
            f"{INSTRUCTIONS_REL} (GitHub Copilot loads both additively).",
            file=sys.stderr,
        )
        errors += 1

    claude_md = repo / CLAUDE_BRIDGE_REL
    if claude_md.is_file():
        claude_text = claude_md.read_text(encoding="utf-8-sig", errors="replace").strip()
        if claude_text != "@AGENTS.md":
            print(
                f"WARNING: {CLAUDE_BRIDGE_REL} coexists alongside {INSTRUCTIONS_REL} with non-bridge content. "
                "Keep CLAUDE.md absent (Claude Code v2.1.277+ falls back to AGENTS.md) or strictly 1 line: '@AGENTS.md'.",
                file=sys.stderr,
            )
            errors += 1
        else:
            print("CLAUDE.md bridge PASS (strictly 1 line: '@AGENTS.md').")

    # Verify flat 1-level skills & zero duplicates across .agents / .claude / .github
    skills_root = repo / eff_skills_dir
    for skill in DAILY_SKILLS:
        skill_file = skills_root / skill / "SKILL.md"
        if not skill_file.is_file():
            print(f"WARNING: missing {eff_skills_dir}/{skill}/SKILL.md", file=sys.stderr)
            errors += 1
        if eff_skills_dir == ".agents/skills":
            policy = skill_file.parent / "agents/openai.yaml"
            if not policy.is_file() or "allow_implicit_invocation: false" not in policy.read_text(encoding="utf-8"):
                print(f"WARNING: missing manual Codex policy for {skill}", file=sys.stderr)
                errors += 1
    for sdir in ALL_SKILL_DIRS:
        root = repo / sdir
        if root.is_dir():
            for skill_md in root.rglob("SKILL.md"):
                rel = skill_md.relative_to(root)
                if len(rel.parts) != 2:
                    print(
                        f"WARNING: Nested skill path (ignored by CLI loaders): {sdir}/{rel.as_posix()}",
                        file=sys.stderr,
                    )
                    errors += 1

    dup_skills = find_duplicate_skills_across_dirs(repo)
    if dup_skills:
        for sname, paths in sorted(dup_skills.items()):
            print(
                f"WARNING: Duplicate skill '{sname}' found across multiple dirs ({', '.join(paths)}) — "
                "causes duplicate skill registration in Copilot.",
                file=sys.stderr,
            )
            errors += 1

    # Warn about unsupported .copilotignore or JetBrains .aiignore misconceptions
    if (repo / ".copilotignore").is_file():
        print(
            "WARNING: .copilotignore detected — GitHub Copilot does NOT natively parse .copilotignore.",
            file=sys.stderr,
        )
    if (repo / ".aiignore").is_file():
        print(
            "WARNING: .aiignore detected — GitHub Copilot ignores JetBrains .aiignore files.",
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
            + ". Confirm Settings -> Tools -> GitHub Copilot does not double-load global rules.",
            file=sys.stderr,
        )

    if eff_mode == "overlay":
        status_paths = [INSTRUCTIONS_REL, ".ds-toolkit/"]
        if eff_bridge:
            status_paths.append(CLAUDE_BRIDGE_REL)
        for skill in DAILY_SKILLS:
            status_paths.append(f"{eff_skills_dir}/{skill}/")
        rc, dirty, _ = run_git(repo, ["status", "--short", "--", *status_paths])
        if rc != 0 or dirty.strip():
            print(f"WARNING: Git status shows overlay paths:\n{dirty.strip()}", file=sys.stderr)
            errors += 1

    if errors > 0:
        print(f"Verification FAILED with {errors} issue(s).", file=sys.stderr)
        return 1

    print(
        f"Verification PASS (mode={eff_mode}, instructions={INSTRUCTIONS_REL}, "
        f"skills={eff_skills_dir} [{len(DAILY_SKILLS)} flat skills], no local file conflicts)."
    )
    return 0


def cmd_bootstrap(args: argparse.Namespace) -> int:
    """Install only the ignored helper on a clone with committed instructions and skills."""
    repo, _ = resolve_git_repo_and_exclude(args.target_repo)
    roots = [
        root for root in ALL_SKILL_DIRS
        if all(is_git_tracked(repo, f"{root}/{name}/SKILL.md") for name in DAILY_SKILLS)
    ]
    if len(roots) != 1 or not is_git_tracked(repo, INSTRUCTIONS_REL):
        print("REFUSED: bootstrap requires tracked AGENTS.md and one complete tracked skill set.", file=sys.stderr)
        return 2
    if is_git_tracked(repo, ".ds-toolkit"):
        print("REFUSED: .ds-toolkit must be local only.", file=sys.stderr)
        return 2
    args.skills_dir = roots[0]
    args.mode = "tracked"
    args.claude_bridge = False
    args.force = False
    args.verify = True
    return cmd_install(args)


def cmd_install(args: argparse.Namespace) -> int:
    repo, exclude_file = resolve_git_repo_and_exclude(args.target_repo)
    mode = args.mode
    skills_dir = args.skills_dir.strip().rstrip("/") if args.skills_dir else CLIENT_TO_SKILL_DIR[args.client]
    if skills_dir not in ALL_SKILL_DIRS:
        print(
            f"error: unsupported --skills-dir '{skills_dir}'. Choose one of: {', '.join(ALL_SKILL_DIRS)}",
            file=sys.stderr,
        )
        return 2
    claude_bridge = bool(args.claude_bridge)

    managed_files = get_managed_files(mode, skills_dir)
    if args.subcommand == "bootstrap":
        managed_files = [item for item in managed_files if item[1] == ".ds-toolkit/ds_context_pack.py"]
    exclude_entries = get_exclude_entries(mode, skills_dir, claude_bridge)

    manifest = load_manifest(repo)
    tracked_hits, untracked_hits, conflict_hits = find_collisions(
        repo, managed_files, manifest, mode, skills_dir, claude_bridge, args.force
    )
    if tracked_hits:
        print(
            f"REFUSED: The following path(s) are ALREADY git-tracked in {repo}: "
            f"{', '.join(tracked_hits)}. Will not overwrite or exclude company-tracked files "
            "(use --mode tracked if standardizing committed config).",
            file=sys.stderr,
        )
        return 2
    if conflict_hits:
        print(
            "REFUSED (double-loading / duplicate-skill conflict): "
            + "; ".join(conflict_hits)
            + ". Resolve existing config or pass --force.",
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
    manifest["skills_dir"] = skills_dir
    manifest["claude_bridge"] = claude_bridge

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

    if claude_bridge:
        bridge_path = repo / CLAUDE_BRIDGE_REL
        with bridge_path.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(CLAUDE_BRIDGE_CONTENT)
        owned[CLAUDE_BRIDGE_REL] = sha256_file(bridge_path)
        preexisting.pop(CLAUDE_BRIDGE_REL, None)
        copied += 1

    save_manifest(repo, manifest)
    (repo / ".ds-toolkit" / "out").mkdir(parents=True, exist_ok=True)

    bridge_note = ", claude_bridge=ON" if claude_bridge else ""
    print(
        f"Installed ds_ai_toolkit into {repo} (mode={mode}, skills_dir={skills_dir}{bridge_note}, "
        f"copied={copied}, preserved={preserved})."
    )
    if args.verify:
        return run_verify(repo, mode=mode, skills_dir=skills_dir)
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    repo, _ = resolve_git_repo_and_exclude(args.target_repo)
    return run_verify(repo, mode=args.mode or None, skills_dir=args.skills_dir or None)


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
    skills_dir = manifest.get("skills_dir", ".agents/skills")
    owned: Dict[str, str] = manifest.get("owned", {})

    removed: List[str] = []
    preserved: List[str] = []

    allowed = {dst for _, dst, _ in get_managed_files("overlay", skills_dir)}
    allowed.add(CLAUDE_BRIDGE_REL)
    if skills_dir not in ALL_SKILL_DIRS or not set(owned).issubset(allowed):
        raise ValueError("Unexpected manifest paths. Review the local installation before uninstall.")
    for rel in owned:
        path = repo / rel
        if path.is_symlink() or repo not in path.resolve().parents:
            raise ValueError("Refusing to uninstall through a linked path.")
    for dst_rel, recorded_sha in list(owned.items()):
        dst_path = repo / dst_rel
        if not dst_path.is_file():
            owned.pop(dst_rel, None)
            continue
        if is_git_tracked(repo, dst_rel):
            owned.pop(dst_rel, None)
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
    # Output files have no ownership hashes. Preserve them, even on --force.
    if out_dir.is_dir() and not out_dir.is_symlink() and not any(out_dir.iterdir()):
        out_dir.rmdir()

    tk_dir = repo / ".ds-toolkit"
    if owned:
        save_manifest(repo, manifest)
    else:
        manifest_path.unlink()
        if tk_dir.is_dir() and not any(tk_dir.iterdir()):
            tk_dir.rmdir()

    retained_entries: List[str] = []
    if tk_dir.is_dir() and not is_git_tracked(repo, ".ds-toolkit"):
        retained_entries.append(".ds-toolkit/")
    if mode == "overlay":
        for rel in (INSTRUCTIONS_REL, CLAUDE_BRIDGE_REL):
            if (repo / rel).is_file() and not is_git_tracked(repo, rel):
                retained_entries.append(rel)
        for skill in DAILY_SKILLS:
            sfile = f"{skills_dir}/{skill}/SKILL.md"
            if (repo / sfile).is_file() and not is_git_tracked(repo, sfile):
                retained_entries.append(f"{skills_dir}/{skill}/")
    write_exclude_block(exclude_file, retained_entries)

    # Clean empty kit skill folders ONLY
    skills_root = repo / skills_dir
    for skill in DAILY_SKILLS:
        sdir = skills_root / skill
        policy_dir = sdir / "agents"
        if (policy_dir.is_dir() and not policy_dir.is_symlink()
                and repo in policy_dir.resolve().parents and not any(policy_dir.iterdir())):
            policy_dir.rmdir()
        if sdir.is_dir() and not any(sdir.iterdir()):
            sdir.rmdir()
    if skills_root.is_dir() and not any(skills_root.iterdir()):
        skills_root.rmdir()
        if skills_root.parent.is_dir() and skills_root.parent != repo and not any(skills_root.parent.iterdir()):
            skills_root.parent.rmdir()

    print(
        f"Uninstalled ds_ai_toolkit from {repo} (removed={len(removed)}, preserved={len(preserved)})."
    )
    if preserved:
        print("Preserved: " + "; ".join(preserved))
    return 0


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Stdlib Python CLI to install, verify, and safely uninstall ds_ai_toolkit (Copilot, Codex, Claude Code)."
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_inst = sub.add_parser("install", help="Install toolkit into a target Git repo")
    p_inst.add_argument("--target-repo", required=True, help="Path to target work Git repository")
    p_inst.add_argument(
        "--mode",
        choices=("overlay", "tracked"),
        default="overlay",
        help="overlay (.git/info/exclude, default) or tracked (standardize committed config)",
    )
    p_inst.add_argument(
        "--client",
        choices=tuple(CLIENT_TO_SKILL_DIR.keys()),
        default="auto",
        help="Target skill directory preset: auto/copilot/codex (.agents/skills), claude (.claude/skills), copilot-legacy (.github/skills)",
    )
    p_inst.add_argument(
        "--skills-dir",
        default="",
        help="Explicit skill directory override (.agents/skills, .claude/skills, or .github/skills)",
    )
    p_inst.add_argument(
        "--claude-bridge",
        action="store_true",
        help="Also write a strictly 1-line CLAUDE.md (`@AGENTS.md`) for Claude Code builds < 2.1.277",
    )
    p_inst.add_argument("--verify", action="store_true", help="Run verification checks after install")
    p_inst.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing unmanaged, conflicting, or locally modified files",
    )

    p_boot = sub.add_parser("bootstrap", help="Install and verify the local packager on a fresh tracked clone")
    p_boot.add_argument("--target-repo", required=True, help="Root of a project with committed toolkit config")

    p_ver = sub.add_parser("verify", help="Verify installed toolkit & no local file conflicts")
    p_ver.add_argument("--target-repo", required=True, help="Path to target work Git repository")
    p_ver.add_argument("--mode", choices=("overlay", "tracked"), default="", help="Override detected mode")
    p_ver.add_argument("--skills-dir", default="", help="Override detected skills directory")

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
        if args.subcommand == "bootstrap":
            return cmd_bootstrap(args)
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
