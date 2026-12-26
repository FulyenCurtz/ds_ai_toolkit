#!/usr/bin/env python3
"""Zero-token, read-only, DLP-checked local diff packager for Python + SQL / ML audits.

Produces a compact, strictly token-bounded Markdown packet (.ds-toolkit/out/audit_packet.md)
designed for 1-shot stateless Ask-mode Cold Audits:
  - Pinned git HEAD SHA, branch, working-tree cleanliness, UTC timestamp, and explicit
    `Audit Completeness` status (`COMPLETE` vs. `INCOMPLETE (...)`)
  - Verbatim Stakeholder Intent, Hard Invariants, and sanitized --eval-note
  - Priority bidirectional Test & Contract Tampering Watch (`tests/`, `contracts/`, `schemas/`, `macros/`)
  - Allowlisted Python / SQL / requirements / pyproject / safe YAML diffs ONLY
    (never leaks excluded non-allowlisted filenames verbatim into packet metadata)
  - Full-packet regex DLP scan across the entire final rendered packet (warning layer that
    fails closed with exit code 3 on high-confidence credentials unless overridden; always
    pair with physical outside-repo data isolation and Copilot Content Exclusions)
  - Optional `--with-skill <name>` and `--copy` 1-paste fallback

Standard library only (Python 3.9+). Safe on Windows and POSIX.
"""

from __future__ import annotations

import argparse
import datetime as dt
import math
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

EXCLUDED_DIRS = {
    "target",
    "dbt_packages",
    "logs",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".ds-toolkit",
    ".trial-kit",
    ".git",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".tox",
    "dist",
    "build",
    "mlruns",
}

ALLOWED_ROOT_PROJECT_FILES = {
    "dbt_project.yml",
    "packages.yml",
    "dependencies.yml",
    "selectors.yml",
    "pyproject.toml",
}

SAFE_YAML_DIRS = {
    "schemas",
    "contracts",
    "models",
    "tests",
    "test",
    "macros",
    "analyses",
    "seeds",
    "snapshots",
}

DENIED_FILENAMES = {
    "profiles.yml",
    "profiles.yaml",
    "secrets.yml",
    "secrets.yaml",
    "credentials.yml",
    "credentials.yaml",
    "poetry.lock",
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "uv.lock",
    "pipfile.lock",
}

DENIED_STEM_KEYWORDS = ("secret", "credential", "passwd", "password")

# Ordinary docs, ignore files, and lockfiles do not require separate code/config audit review.
# Any OTHER excluded path (e.g., config/*.yaml, .csv, .ipynb, .sh, .json, .toml) flags INCOMPLETE.
BENIGN_EXCLUDED_EXTS = {".md", ".rst"}
BENIGN_EXCLUDED_FILENAMES = {
    ".gitignore",
    ".gitattributes",
    ".editorconfig",
    ".python-version",
    "license",
    "uv.lock",
    "poetry.lock",
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "pipfile.lock",
}

SKILL_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")

REMOVED_TAMPER_PATTERNS = re.compile(
    r"(assert\b|assert_no_future_leakage|assert_fit_isolation|assert_join_conserves|"
    r"assert_slice|assert_market|pytest\.mark|not_null|unique\b|relationships\b|"
    r"accepted_values|severity\s*:|threshold|atol\b|rtol\b|tolerance|expected_|"
    r"raise\s+AssertionError|\bwhere\b)",
    re.IGNORECASE,
)

ADDED_TAMPER_PATTERNS = re.compile(
    r"(pytest\.mark\.skip|pytest\.mark\.xfail|unittest\.skip|@skip\b|"
    r"severity\s*:\s*['\"]?warn\b|enabled\s*:\s*false\b|"
    r"where\s*[:=]?\s*['\"]?\s*1\s*=\s*0\b|if\s+False\s*:|"
    r"#\s*noqa\b|#\s*type:\s*ignore\b|\batol\s*=|\brtol\s*=|\btolerance\s*=)",
    re.IGNORECASE,
)

# --- DLP Secret & PII Patterns (Warning Layer — Pair With Outside-Repo Data + Content Exclusions) ---

PRIVATE_KEY_BLOCK_RE = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"
)
PRIVATE_KEY_HDR_RE = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")
TOKEN_SECRET_PATTERNS: Tuple[Tuple[str, re.Pattern], ...] = (
    ("aws_key", re.compile(r"\b(?:AKIA|ASIA|AIDA|AROA)[0-9A-Z]{16}\b")),
    (
        "github_token",
        re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b|\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    ),
    ("api_key", re.compile(r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{20,}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("bearer_token", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{16,}")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
)
URI_CRED_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://[^/\s:@\"']{1,64}:)([^/\s@\"']{2,})(@[^\s\"']+)")
SECRET_ASSIGN_RE = re.compile(
    r"(?i)(\b(?:db_|api_|auth_|aws_|gcp_|azure_|redshift_|client_|private_|secret_)?(?:password|passwd|pwd|secret|api_key|apikey|access_key|auth_token|private_key|client_secret)\b\s*[:=]\s*)(['\"]?)([^\s'\",;#\)\}]{4,})\2"
)
SAFE_ASSIGN_PREFIXES = (
    "os.environ",
    "os.getenv",
    "env_var",
    "var(",
    "env(",
    "${",
    "{{",
    "<",
    "[redacted",
    "none",
    "null",
    "true",
    "false",
    "self.",
    "cfg.",
    "config.",
    "args.",
)

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
CARD_CANDIDATE_RE = re.compile(r"\b(?:\d[ -]?){13,19}\b")
USER_PATH_RE = re.compile(
    r"(?i)(?:[A-Z]:\\Users\\[^\\\s`\"'<>|]+|[A-Z]:/Users/[^/\s`\"'<>|]+|/Users/[^/\s`\"'<>|]+|/home/[^/\s`\"'<>|]+)"
)


def est_tokens(text: str) -> int:
    byte_len = len(text.encode("utf-8", errors="replace"))
    return math.ceil(byte_len / 3)


def strip_yaml_frontmatter(text: str) -> str:
    cleaned = text.lstrip("\ufeff")
    lines = cleaned.splitlines()
    if lines and lines[0].strip() == "---":
        for idx in range(1, len(lines)):
            if lines[idx].strip() in ("---", "..."):
                return "\n".join(lines[idx + 1 :]).strip()
    return cleaned.strip()


def load_skill_body(repo: Path, skill_name: str) -> Tuple[str, Path]:
    name = skill_name.strip()
    if not SKILL_NAME_RE.match(name):
        raise ValueError(
            f"Invalid --with-skill name '{skill_name}'. Use lowercase letters, digits, hyphens, or underscores only."
        )
    toolkit_root = Path(__file__).resolve().parent.parent
    candidates = [
        repo / ".agents" / "skills" / name / "SKILL.md",
        repo / ".claude" / "skills" / name / "SKILL.md",
        repo / ".github" / "skills" / name / "SKILL.md",
        toolkit_root / ".agents" / "skills" / name / "SKILL.md",
    ]
    for cand in candidates:
        if cand.is_file():
            raw = cand.read_text(encoding="utf-8-sig", errors="replace")
            body = strip_yaml_frontmatter(raw)
            if not body:
                raise ValueError(f"Skill file '{cand}' has an empty body after stripping frontmatter.")
            return body, cand
    searched = ", ".join(str(p) for p in candidates)
    raise FileNotFoundError(
        f"Skill '{name}' not found (checked: {searched}). "
        "Run `python scripts/toolkit_sync.py install --target-repo <repo>` first."
    )


def copy_to_clipboard(text: str) -> Tuple[bool, str]:
    if sys.platform == "win32":
        clip_bin = shutil.which("clip.exe") or shutil.which("clip")
        if not clip_bin:
            return False, "clip.exe not found on PATH"
        proc = subprocess.run([clip_bin], input=text.encode("utf-16"), capture_output=True)
        return (True, "clip.exe") if proc.returncode == 0 else (False, f"clip.exe exited {proc.returncode}")

    if sys.platform == "darwin":
        pbcopy = shutil.which("pbcopy")
        if not pbcopy:
            return False, "pbcopy not found on PATH"
        proc = subprocess.run([pbcopy], input=text.encode("utf-8"), capture_output=True)
        return (True, "pbcopy") if proc.returncode == 0 else (False, f"pbcopy exited {proc.returncode}")

    for cmd in (["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]):
        exe = shutil.which(cmd[0])
        if exe:
            proc = subprocess.run([exe, *cmd[1:]], input=text.encode("utf-8"), capture_output=True)
            return (True, cmd[0]) if proc.returncode == 0 else (False, f"{cmd[0]} exited {proc.returncode}")
    return False, "no supported clipboard utility found"


def luhn_valid(digits: str) -> bool:
    if not (13 <= len(digits) <= 19) or not digits.isdigit():
        return False
    if len(set(digits)) == 1:
        return False
    total = 0
    for i, ch in enumerate(digits[::-1]):
        d = ord(ch) - 48
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def redact_text(text: str) -> Tuple[str, Dict[str, int]]:
    counts = {"secrets": 0, "pii": 0, "paths": 0}
    out = text

    def _sub_secret(pattern: re.Pattern, repl: str, src: str) -> str:
        new_src, n = pattern.subn(repl, src)
        counts["secrets"] += n
        return new_src

    out = _sub_secret(PRIVATE_KEY_BLOCK_RE, "[REDACTED_SECRET]", out)
    out = _sub_secret(PRIVATE_KEY_HDR_RE, "[REDACTED_SECRET]", out)
    for _, pat in TOKEN_SECRET_PATTERNS:
        out = _sub_secret(pat, "[REDACTED_SECRET]", out)

    def _uri_repl(m: re.Match) -> str:
        val = m.group(2)
        if val.startswith("[REDACTED") or val.startswith("${") or val.startswith("{{"):
            return m.group(0)
        counts["secrets"] += 1
        return f"{m.group(1)}[REDACTED_SECRET]{m.group(3)}"

    out = URI_CRED_RE.sub(_uri_repl, out)

    def _assign_repl(m: re.Match) -> str:
        prefix, quote, val = m.group(1), m.group(2), m.group(3)
        lv = val.lower()
        if any(lv.startswith(sp) for sp in SAFE_ASSIGN_PREFIXES):
            return m.group(0)
        if quote == "" and re.match(r"^[A-Za-z_][A-Za-z0-9_.]*$", val) and not any(c.isdigit() for c in val):
            return m.group(0)
        counts["secrets"] += 1
        return f"{prefix}{quote}[REDACTED_SECRET]{quote}"

    out = SECRET_ASSIGN_RE.sub(_assign_repl, out)

    out, n_email = EMAIL_RE.subn("[REDACTED_EMAIL]", out)
    counts["pii"] += n_email
    out, n_ssn = SSN_RE.subn("[REDACTED_SSN]", out)
    counts["pii"] += n_ssn

    def _card_repl(m: re.Match) -> str:
        raw = m.group(0)
        digits = re.sub(r"[ -]", "", raw)
        if luhn_valid(digits):
            counts["pii"] += 1
            return "[REDACTED_CARD]"
        return raw

    out = CARD_CANDIDATE_RE.sub(_card_repl, out)

    out, n_path = USER_PATH_RE.subn("<USER_HOME>", out)
    counts["paths"] += n_path
    return out, counts


def run_git(repo: Path, args: Sequence[str]) -> Tuple[int, str, str]:
    proc = subprocess.run(
        ["git", "-c", "core.quotePath=false", *args],
        cwd=str(repo),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, proc.stdout, proc.stderr


def is_excluded_path(rel_path: str) -> bool:
    norm = rel_path.replace("\\", "/").removeprefix("./")
    parts = [p for p in norm.split("/") if p]
    if not parts:
        return True
    if any(p in EXCLUDED_DIRS for p in parts[:-1]) or parts[-1] in EXCLUDED_DIRS:
        return True

    name = parts[-1]
    name_low = name.lower()
    if name_low in DENIED_FILENAMES or name_low.startswith(".env"):
        return True

    stem_low = Path(name_low).stem
    if any(kw in stem_low for kw in DENIED_STEM_KEYWORDS):
        return True

    suffix = Path(name_low).suffix
    if suffix in {".py", ".sql"}:
        return False
    if name_low in ALLOWED_ROOT_PROJECT_FILES:
        return False
    if name_low.startswith("requirements") and suffix == ".txt":
        return False
    if suffix in {".yml", ".yaml"} and any(d in SAFE_YAML_DIRS for d in (p.lower() for p in parts[:-1])):
        return False
    return True


def is_benign_excluded_path(rel_path: str) -> bool:
    """Return True only for plain docs, ignore files, and lockfiles safe to omit without INCOMPLETE."""
    norm = rel_path.replace("\\", "/").removeprefix("./")
    parts = [p for p in norm.split("/") if p]
    if not parts:
        return False
    name_low = parts[-1].lower()
    if name_low in BENIGN_EXCLUDED_FILENAMES:
        return True
    suffix = Path(name_low).suffix
    if suffix in BENIGN_EXCLUDED_EXTS:
        # Data contracts and agent instructions can change the meaning of an otherwise clean patch.
        if name_low in {"grain_and_joins.md", "agents.md", "claude.md", "skill.md", "copilot-instructions.md"}:
            return False
        return True
    return False


def is_test_or_contract_path(rel_path: str) -> bool:
    norm = rel_path.replace("\\", "/").removeprefix("./").lower()
    parts = [p for p in norm.split("/") if p]
    if not parts:
        return False
    name = parts[-1]
    suffix = Path(name).suffix
    if any(d in parts for d in ("tests", "test", "contracts")):
        return True
    if name.startswith("test_") or name.endswith("_test.py") or name in {"conftest.py", "contracts.py"}:
        return True
    if name == "dbt_project.yml":
        return True
    if "macros" in parts[:-1] and suffix == ".sql":
        return True
    if suffix in {".yml", ".yaml"} and any(
        d in parts[:-1] for d in ("schemas", "contracts", "models", "macros", "tests", "test", "snapshots")
    ):
        return True
    return False


def resolve_base_ref(repo: Path, requested_base: str) -> Tuple[str, str]:
    candidates = [requested_base]
    for fb in ("main", "master", "origin/main", "origin/master", "HEAD~1"):
        if fb not in candidates:
            candidates.append(fb)
    for ref in candidates:
        rc, _, _ = run_git(repo, ["rev-parse", "--verify", "--quiet", ref])
        if rc == 0:
            note = "" if ref == requested_base else f" (fallback from `{requested_base}`)"
            return ref, note
    return "4b825dc642cb6eb9a060e54bf8d69288fbee4904", " (initial-commit empty tree)"


def split_unified_diff_by_file(diff_text: str) -> List[Tuple[str, str]]:
    chunks: List[Tuple[str, str]] = []
    current_path: Optional[str] = None
    current_lines: List[str] = []
    for line in diff_text.splitlines(keepends=True):
        if line.startswith("diff --git "):
            if current_path is not None:
                chunks.append((current_path, "".join(current_lines)))
            m = re.match(r'^diff --git (?:"a/(.+?)"|a/(.+?)) (?:"b/(.+?)"|b/(.+?))\s*$', line)
            if m:
                current_path = m.group(3) or m.group(4) or line.strip()
            else:
                current_path = line.strip()
            current_lines = [line]
        else:
            if current_path is not None:
                current_lines.append(line)
    if current_path is not None:
        chunks.append((current_path, "".join(current_lines)))
    return chunks


def build_untracked_diff_chunks(repo: Path, existing_paths: set) -> Tuple[List[Tuple[str, str]], List[str]]:
    """Synthesize unified diffs for untracked allowlisted files; track excluded untracked paths separately."""
    rc, out, _ = run_git(repo, ["ls-files", "-z", "--others", "--exclude-standard"])
    if rc != 0:
        raise RuntimeError("Could not enumerate untracked paths")
    chunks: List[Tuple[str, str]] = []
    skipped_untracked: List[str] = []
    for rel in out.split("\0"):
        if not rel or rel in existing_paths:
            continue
        if is_excluded_path(rel):
            skipped_untracked.append(rel)
            continue
        fp = repo / rel
        if not fp.is_file() or fp.is_symlink() or repo not in fp.resolve().parents:
            skipped_untracked.append(rel)
            continue
        raw = fp.read_text(encoding="utf-8", errors="replace")
        lines = raw.splitlines()
        body = "\n".join(f"+{ln}" for ln in lines)
        chunk = (
            f"diff --git a/{rel} b/{rel}\n"
            f"new file mode 100644\n"
            f"--- /dev/null\n"
            f"+++ b/{rel}\n"
            f"@@ -0,0 +1,{len(lines)} @@\n"
            f"{body}\n"
        )
        chunks.append((rel, chunk))
    return chunks, skipped_untracked


def summarize_excluded_extensions(skipped_paths: Sequence[str]) -> str:
    """Summarize excluded files strictly by extension count — NEVER emit excluded filenames."""
    if not skipped_paths:
        return "0"
    ext_counts: Counter = Counter()
    for p in skipped_paths:
        ext = Path(p).suffix.lower() or "(no-ext)"
        ext_counts[ext] += 1
    parts = [f"`{ext}` ({cnt})" for ext, cnt in sorted(ext_counts.items())]
    return f"{len(skipped_paths)} omitted by extension: " + ", ".join(parts)


def extract_tamper_alerts(test_chunks: Sequence[Tuple[str, str]]) -> List[str]:
    alerts: List[str] = []
    for path, chunk in test_chunks:
        for line in chunk.splitlines():
            if line.startswith("-") and not line.startswith("---"):
                body = line[1:].strip()
                if body and REMOVED_TAMPER_PATTERNS.search(body):
                    snippet = body[:140] + ("..." if len(body) > 140 else "")
                    alerts.append(f"- `{path}` removed/edited: `{snippet}`")
            elif line.startswith("+") and not line.startswith("+++"):
                body = line[1:].strip()
                if body and ADDED_TAMPER_PATTERNS.search(body):
                    snippet = body[:140] + ("..." if len(body) > 140 else "")
                    alerts.append(f"- `{path}` added bypass/weakening: `{snippet}`")
    return alerts


def clamp_to_token_budget(text: str, max_tokens: int) -> Tuple[str, bool]:
    if est_tokens(text) <= max_tokens:
        return text, False
    suffix = "\n\n... [hard-clamped to --max-tokens budget — INCOMPLETE]\n"
    target_bytes = max(64, (max_tokens - est_tokens(suffix)) * 3)
    encoded = text.encode("utf-8", errors="replace")[:target_bytes]
    clamped = encoded.decode("utf-8", errors="ignore").rstrip()
    result = clamped + suffix
    while est_tokens(result) > max_tokens and len(clamped) > 20:
        clamped = clamped[:-20].rstrip()
        result = clamped + suffix
    return result, True


def build_packet(args: argparse.Namespace) -> Tuple[str, int, Dict[str, int], List[str], List[str]]:
    repo = Path(args.repo).resolve()
    rc, _, err = run_git(repo, ["rev-parse", "--is-inside-work-tree"])
    if rc != 0:
        raise RuntimeError(f"Not a git repository: {repo} ({err.strip()})")

    skill_body = ""
    skill_name = (args.with_skill or "").strip()
    if skill_name:
        skill_body, _ = load_skill_body(repo, skill_name)

    checked_at = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    _, branch_out, _ = run_git(repo, ["rev-parse", "--abbrev-ref", "HEAD"])
    branch = branch_out.strip() or "DETACHED"
    _, head_out, _ = run_git(repo, ["rev-parse", "--short", "HEAD"])
    head_sha = head_out.strip() or "UNBORN"
    status_rc, status_out, _ = run_git(repo, ["status", "--short"])
    dirty_lines = [ln for ln in status_out.splitlines() if ln.strip()]
    base_ref, base_note = resolve_base_ref(repo, args.base)

    intent_text = args.intent or ""
    if args.intent_file:
        intent_text = Path(args.intent_file).read_text(encoding="utf-8").strip()
    if not intent_text.strip():
        intent_text = "[NOT PROVIDED — supply --intent for accurate grading]"

    diff_range = (
        f"{base_ref}...HEAD"
        if "..." not in base_ref and base_ref != "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
        else f"{base_ref}..HEAD"
    )
    # Classify both sides of a move independently, including a contract renamed to ordinary Markdown.
    diff_target = base_ref if args.include_working_tree else diff_range
    diff_rc, raw_diff, _ = run_git(repo, ["diff", "--no-renames", f"--unified={args.context_lines}", diff_target])

    incomplete_reasons: List[str] = []
    if status_rc != 0:
        incomplete_reasons.append("git status failed")
    if base_ref != args.base:
        incomplete_reasons.append("requested base unavailable, verify fallback")
    if diff_rc != 0:
        incomplete_reasons.append(f"git diff failed (exit {diff_rc})")
    if intent_text.startswith("[NOT PROVIDED"):
        incomplete_reasons.append("missing stakeholder intent")
    if not (args.invariants or "").strip():
        incomplete_reasons.append("missing invariants")

    all_chunks = split_unified_diff_by_file(raw_diff) if diff_rc == 0 else []
    skipped_untracked: List[str] = []
    if args.include_working_tree:
        seen = {p for p, _ in all_chunks}
        ut_chunks, skipped_untracked = build_untracked_diff_chunks(repo, seen)
        all_chunks.extend(ut_chunks)

    included_chunks: List[Tuple[str, str]] = []
    skipped_paths: List[str] = list(skipped_untracked)
    for path, chunk in all_chunks:
        if is_excluded_path(path):
            skipped_paths.append(path)
        else:
            included_chunks.append((path, chunk))

    if dirty_lines and not args.include_working_tree:
        incomplete_reasons.append(
            f"working tree dirty ({len(dirty_lines)} uncommitted path(s) omitted; commit or pass --include-working-tree)"
        )
    material_skipped = [p for p in skipped_paths if not is_benign_excluded_path(p)]
    if material_skipped:
        incomplete_reasons.append(f"{len(material_skipped)} excluded path(s) require separate review")
    if any("\nBinary files " in chunk for _, chunk in included_chunks):
        incomplete_reasons.append("binary changes require separate review")
    if any(Path(p).suffix.lower() == ".ipynb" for p in skipped_paths):
        incomplete_reasons.append(
            "excluded .ipynb file(s) present (policy: use plain .py scripts in analysis/)"
        )
    if not included_chunks:
        incomplete_reasons.append("no allowlisted .py/.sql/YAML diffs included")
    if not args.eval_note.strip():
        incomplete_reasons.append("no --eval-note test/eval status supplied")

    total_counts = {"secrets": 0, "pii": 0, "paths": 0}
    secret_files: List[str] = []

    def _redact_and_track(label: str, raw: str) -> str:
        redacted, c = redact_text(raw)
        for k in total_counts:
            total_counts[k] += c[k]
        if c["secrets"] > 0 and label not in secret_files:
            secret_files.append(label)
        return redacted

    skill_clean = _redact_and_track(f"--with-skill:{skill_name}", skill_body) if skill_body else ""
    intent_clean = _redact_and_track("--intent", intent_text.strip())
    invariants_raw = (
        (args.invariants or "").strip()
        or "[None specified — verify grain, null handling, leakage, and slice/OOT validity]"
    )
    invariants_clean = _redact_and_track("--invariants", invariants_raw)
    eval_note_clean = _redact_and_track("--eval-note", args.eval_note.strip()) if args.eval_note.strip() else ""

    redacted_chunks: List[Tuple[str, str]] = []
    for p, c in included_chunks:
        safe_p, _ = redact_text(p)
        redacted_chunks.append((safe_p, _redact_and_track(safe_p, c)))

    test_chunks = [(p, c) for p, c in redacted_chunks if is_test_or_contract_path(p)]
    code_chunks = [(p, c) for p, c in redacted_chunks if not is_test_or_contract_path(p)]
    tamper_alerts = extract_tamper_alerts(test_chunks)

    # First pass to calculate remaining diff budget cleanly
    dirty_str = f"DIRTY ({len(dirty_lines)} modified/untracked)" if dirty_lines else "CLEAN"
    excl_summary = summarize_excluded_extensions(skipped_paths)

    def _render_header(completeness_list: Sequence[str], counts_snapshot: Dict[str, int]) -> str:
        comp_str = "INCOMPLETE (" + "; ".join(completeness_list) + ")" if completeness_list else "COMPLETE"
        dlp_line = (
            f"secrets={counts_snapshot['secrets']}, pii={counts_snapshot['pii']}, paths={counts_snapshot['paths']} "
            "(regex warning layer — not a security boundary)"
            + (" [REDACTED VIA --allow-redacted-secrets]" if counts_snapshot["secrets"] > 0 else "")
        )
        meta_lines = [
            "# DS Audit Context Packet (0-Token Read-Only Diff)",
            "",
            f"- **Audit Completeness:** `{comp_str}`",
            f"- **checked_at (UTC):** `{checked_at}`",
            f"- **Repo / Branch / HEAD:** `{repo.name}` | `{branch}` | `{head_sha}`",
            f"- **Base Ref:** `{base_ref}`{base_note} | **Working Tree:** `{dirty_str}`",
            f"- **Diff Scope:** `{'base -> working tree (+untracked)' if args.include_working_tree else diff_range}` | **Allowlisted Files:** `{len(redacted_chunks)}` | **Excluded:** {excl_summary}",
            f"- **DLP Summary:** `{dlp_line}`",
        ]
        if skill_name:
            meta_lines.append(
                f"- **Embedded Skill:** `/{skill_name}` (YAML frontmatter stripped for 1-paste read-only review)"
            )

        sections: List[str] = []
        sections.extend(
            [
                "\n".join(meta_lines),
                *([skill_clean] if skill_clean else []),
                f"## Stakeholder Intent\n{intent_clean}",
                f"## Hard Invariants\n{invariants_clean}",
            ]
        )
        if eval_note_clean:
            sections.append(f"## Sanitized Eval Note (User-Provided)\n{eval_note_clean}")

        manifest_lines = ["## Changed Allowlisted Files"]
        if redacted_chunks:
            for p, c in redacted_chunks:
                tag = " *(TEST/CONTRACT)*" if is_test_or_contract_path(p) else ""
                added = sum(1 for ln in c.splitlines() if ln.startswith("+") and not ln.startswith("+++"))
                removed = sum(1 for ln in c.splitlines() if ln.startswith("-") and not ln.startswith("---"))
                manifest_lines.append(f"- `{p}` (`+{added}/-{removed}`){tag}")
        else:
            manifest_lines.append("- *(No matching allowlisted `.py`/`.sql`/YAML diffs found.)*")
        if skipped_paths:
            manifest_lines.append(
                f"- *Non-allowlisted paths omitted (filenames withheld for DLP):* {excl_summary}"
            )
        sections.append("\n".join(manifest_lines))

        tamper_lines = ["## Test & Contract Tampering Watch (PRIORITY)"]
        if not test_chunks:
            tamper_lines.append(
                "- No test/contract diffs included. Check omissions against the local change list."
            )
        elif tamper_alerts:
            tamper_lines.append("**Potential gate/assertion edits or bypasses detected (inspect closely):**")
            tamper_lines.extend(tamper_alerts[:20])
        else:
            tamper_lines.append(
                "- Test/contract files changed; no obvious assertion deletions or skip/warn weakenings detected."
            )
        sections.append("\n".join(tamper_lines))
        return "\n\n---\n\n".join(sections)

    prelim_header = _render_header(incomplete_reasons + ["budget truncation reserve"], total_counts)
    footer_reserve = 90
    remaining_tokens = max(0, args.max_tokens - est_tokens(prelim_header) - footer_reserve)

    diff_sections: List[str] = []
    omitted_diffs: List[str] = []

    ordered_chunks = [("TEST/CONTRACT DIFF", test_chunks), ("CODE / SQL / SCHEMA DIFF", code_chunks)]
    for label, group in ordered_chunks:
        if not group:
            continue
        group_blocks: List[str] = []
        section_overhead = est_tokens(f"\n\n---\n\n## {label}\n\n")
        for path, chunk in group:
            block = f"### `{path}`\n```diff\n{chunk.rstrip()}\n```"
            cost = est_tokens(block) + (section_overhead if not group_blocks else 2)
            if cost <= remaining_tokens:
                group_blocks.append(block)
                remaining_tokens -= cost
            elif remaining_tokens >= 140:
                avail_for_chunk = (
                    remaining_tokens
                    - est_tokens(f"### `{path}` *(TRUNCATED)*\n```diff\n\n... [truncated]\n```")
                    - section_overhead
                    - 4
                )
                if avail_for_chunk >= 40:
                    max_chars = max(80, avail_for_chunk * 3)
                    trimmed = chunk[:max_chars].rstrip()
                    block = f"### `{path}` *(TRUNCATED)*\n```diff\n{trimmed}\n... [truncated]\n```"
                    group_blocks.append(block)
                    remaining_tokens = 0
                    omitted_diffs.append(f"`{path}` (truncated)")
                else:
                    omitted_diffs.append(f"`{path}` (omitted — over `--max-tokens {args.max_tokens}`)")
            else:
                omitted_diffs.append(f"`{path}` (omitted — over `--max-tokens {args.max_tokens}`)")
        if group_blocks:
            diff_sections.append(f"## {label}\n\n" + "\n\n".join(group_blocks))

    if omitted_diffs:
        incomplete_reasons.append(f"{len(omitted_diffs)} file diff(s) truncated/omitted by --max-tokens")

    header_blob = _render_header(incomplete_reasons, total_counts)
    final_parts = [header_blob]
    if diff_sections:
        final_parts.extend(diff_sections)
    if omitted_diffs:
        final_parts.append(
            "## Budget Truncation Notice\nTruncated/omitted to stay within "
            f"`--max-tokens {args.max_tokens}`:\n- " + "\n- ".join(omitted_diffs)
        )

    raw_packet = "\n\n---\n\n".join(final_parts) + "\n"

    # Defense-in-depth: run DLP scan over the ENTIRE final rendered packet (including metadata/headers)
    packet, extra_counts = redact_text(raw_packet)
    for k in total_counts:
        total_counts[k] += extra_counts[k]
    if extra_counts["secrets"] > 0 and "packet-metadata" not in secret_files:
        secret_files.append("packet-metadata")

    # Update DLP summary line if final metadata pass caught additional PII/paths
    if any(extra_counts.values()):
        header_blob = _render_header(incomplete_reasons, total_counts)
        final_parts[0] = header_blob
        packet, _ = redact_text("\n\n---\n\n".join(final_parts) + "\n")

    packet, was_clamped = clamp_to_token_budget(packet, args.max_tokens)
    if was_clamped:
        incomplete_reasons.append("packet hard-clamped to --max-tokens")
        final_parts[0] = _render_header(incomplete_reasons, total_counts)
        packet, _ = redact_text("\n\n---\n\n".join(final_parts) + "\n")
        packet, _ = clamp_to_token_budget(packet, args.max_tokens)

    return packet, est_tokens(packet), total_counts, secret_files, incomplete_reasons


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Pack a compact, read-only, DLP-checked Python/SQL/ML diff & test-tamper audit packet."
    )
    parser.add_argument("--repo", default=".", help="Path to target Git repository (default: .)")
    parser.add_argument("--base", default="main", help="Base branch/ref for diff (default: main)")
    parser.add_argument(
        "--context-lines", type=int, default=3, metavar="N",
        help="Lines around each tracked diff hunk (default: 3). Wider context shares the same packet budget.",
    )
    parser.add_argument("--intent", default="", help="Verbatim Stakeholder Intent string")
    parser.add_argument("--intent-file", default="", help="File containing verbatim Stakeholder Intent")
    parser.add_argument("--invariants", default="", help="Hard invariants (grain, cutoff, slice/OOT rules)")
    parser.add_argument(
        "--eval-note",
        default="",
        help="Sanitized local test/eval status (e.g., 'pytest: 18 passed; slow-mover WAPE 0.41->0.29')",
    )
    parser.add_argument(
        "--include-working-tree",
        action="store_true",
        help="Diff base against working tree (staged + unstaged + allowlisted untracked files)",
    )
    parser.add_argument(
        "--with-skill",
        default="",
        help="Optional Agent Skill name (e.g., cold-audit) embedded without YAML frontmatter for 1-paste fallback",
    )
    parser.add_argument(
        "--copy",
        action="store_true",
        help="Also copy the finished DLP-approved packet to the system clipboard",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=4000,
        help="Hard estimated token budget for the output packet (default: 4000)",
    )
    parser.add_argument(
        "--allow-redacted-secrets",
        action="store_true",
        help="Write packet with [REDACTED_SECRET] placeholders instead of failing closed (exit 3)",
    )
    parser.add_argument(
        "--out",
        default=".ds-toolkit/out/audit_packet.md",
        help="Output markdown path (relative to --repo unless absolute)",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    if args.context_lines < 0:
        print("error: --context-lines must be >= 0", file=sys.stderr)
        return 2
    if args.max_tokens < 200:
        print("error: --max-tokens must be >= 200", file=sys.stderr)
        return 2
    try:
        packet, tokens, counts, secret_files, incomplete_reasons = build_packet(args)
    except (ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if counts["secrets"] > 0 and not args.allow_redacted_secrets:
        print(
            f"BLOCKED (exit 3): Detected {counts['secrets']} high-confidence secret/credential "
            f"pattern(s) in: {', '.join(secret_files)}. Refused to write or copy audit packet (fail-closed). "
            "Remove credentials from the diff, or re-run with --allow-redacted-secrets.",
            file=sys.stderr,
        )
        return 3

    repo = Path(args.repo).resolve()
    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = repo / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(packet)

    clip_note = ""
    if args.copy:
        ok, detail = copy_to_clipboard(packet)
        if ok:
            clip_note = f"; copied to clipboard via {detail}"
        else:
            print(f"WARNING: --copy failed ({detail}); packet still saved to {out_path}", file=sys.stderr)

    status_tag = "COMPLETE" if not incomplete_reasons else f"INCOMPLETE ({len(incomplete_reasons)} flag(s))"
    print(
        f"wrote {out_path} [{status_tag}] (~{tokens} est. tokens; "
        f"redacted secrets={counts['secrets']}, pii={counts['pii']}, paths={counts['paths']}{clip_note})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
