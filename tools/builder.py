"""
Builder - Handles copying project files to the .builds directory
while respecting the IGNORE_FILE exclusion list.

Key design: uses os.walk() with in-place directory pruning so that
ignored directories (e.g. .venv, media, logs) are NEVER descended into.
This is fundamentally different from rglob("*") which collects every path
in the entire tree first, causing 17k+ file scans on large projects.
"""

import fnmatch
import os
import shutil
from pathlib import Path
from typing import List

from tools.config import DeployConfig
from tools.console import (
    print_info,
    print_success,
    print_warning,
    Spinner,
)

# The root .builds directory (relative to this dev tool's location)
BUILDS_ROOT = Path(__file__).parent.parent / ".builds"


# ─── Ignore Pattern Loading ───────────────────────────────────────────────────

def _load_ignore_patterns(project_dir: Path, ignore_file_path: str | None) -> List[str]:
    """
    Load ignore patterns from the file referenced in IGNORE_FILE config.
    The path in config is relative to the project root.
    Always ignores core build/runtime artifacts regardless of ignore file.
    """
    base_ignores = [
        ".server/config.yaml",
        ".venv",
        "__pycache__",
        "*.pyc",
        "*.pyo",
        ".git",
        ".builds",
        ".DS_Store",
        "Thumbs.db",
    ]

    if not ignore_file_path:
        return base_ignores

    ignore_path = project_dir / ignore_file_path
    if not ignore_path.exists():
        print_warning(f"IGNORE_FILE not found at '{ignore_path}' — skipping custom ignores.")
        return base_ignores

    lines = []
    with ignore_path.open("r", encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                lines.append(stripped)

    # Also ignore the ignore file itself (e.g. ".server/ignore.txt")
    ignore_filename = Path(ignore_file_path).name
    if ignore_filename not in lines:
        lines.append(ignore_filename)

    print_info(f"Loaded {len(lines)} custom pattern(s) from '{ignore_file_path}'")
    return base_ignores + lines


# ─── Pattern Matching ─────────────────────────────────────────────────────────

def _normalize_pattern(pat: str) -> str:
    """Strip trailing slashes and normalize to forward slashes."""
    return pat.replace("\\", "/").rstrip("/")


def _is_ignored(rel_posix: str, name: str, patterns: List[str]) -> bool:
    """
    Check whether a file or directory should be ignored.

    Args:
        rel_posix: Relative path from project root using forward slashes.
                   e.g. "modules/hr/migrations/__pycache__"
        name:      Just the filename or dirname (last component).
        patterns:  List of gitignore-style patterns.

    Pattern logic:
    - No '/' and no '**' → match against any single path component by name
    - Starts with '**/'  → match the suffix of the path
    - Contains '/'       → anchored match from project root
    """
    for raw_pattern in patterns:
        pattern = _normalize_pattern(raw_pattern)

        # ── Simple name-only pattern (most common) ────────────────────────────
        # e.g. ".venv", "__pycache__", "*.pyc", ".git"
        if "/" not in pattern and "**" not in pattern:
            if fnmatch.fnmatch(name, pattern):
                return True
            # Also check if any ancestor component matches (deep path safety net)
            # e.g. ".venv/lib/python3.11/site-packages" → ".venv" matches component
            for part in rel_posix.split("/")[:-1]:
                if fnmatch.fnmatch(part, pattern):
                    return True
            continue

        # ── Double-star prefix pattern ────────────────────────────────────────
        # e.g. "**/__pycache__", "**/*.py[cod]", "**/*$py.class"
        if pattern.startswith("**/"):
            tail = pattern[3:]  # e.g. "__pycache__" or "*.py[cod]"
            # Match against any suffix of the relative path
            parts = rel_posix.split("/")
            for i in range(len(parts)):
                candidate = "/".join(parts[i:])
                if fnmatch.fnmatch(candidate, tail):
                    return True
            continue

        # ── Anchored path pattern ─────────────────────────────────────────────
        # e.g. "logs/", "media/", ".env"
        if fnmatch.fnmatch(rel_posix, pattern):
            return True

    return False


# ─── Build Directory ──────────────────────────────────────────────────────────

def prepare_build_dir(project_name: str) -> Path:
    """
    Create a fresh build directory for the project under .builds/.
    Returns the path to the newly created build directory.
    """
    build_dir = BUILDS_ROOT / project_name

    if build_dir.exists():
        print_info(f"Cleaning existing build directory: {build_dir}")
        shutil.rmtree(build_dir)

    build_dir.mkdir(parents=True, exist_ok=True)
    return build_dir


# ─── File Copy ────────────────────────────────────────────────────────────────

def copy_project_files(project_dir: Path, build_dir: Path, config: DeployConfig) -> int:
    """
    Copy all project files from project_dir to build_dir,
    excluding files and directories matched by ignore patterns.

    Uses os.walk() with in-place directory pruning:
    → ignored directories are removed from dirs[] before os.walk descends,
      so their contents are never even visited. This is the critical fix
      versus rglob("*") which scans the full tree before filtering.

    Returns the total number of files copied.
    """
    patterns = _load_ignore_patterns(project_dir, config.ignore_file)
    copied = 0
    skipped_files = 0
    skipped_dirs = 0

    spinner = Spinner("Copying project files...")
    print()

    for root, dirs, files in os.walk(str(project_dir)):
        root_path = Path(root)

        try:
            root_rel = root_path.relative_to(project_dir)
        except ValueError:
            continue

        # POSIX relative path from project root, e.g. "modules/hr" or "."
        root_posix = root_rel.as_posix()

        # ── Prune ignored directories IN-PLACE ────────────────────────────────
        # This is the key: modifying dirs[:] tells os.walk to skip descent.
        # Without this, os.walk would still recurse into .venv, media, logs, etc.
        keep = []
        for d in dirs:
            dir_posix = f"{root_posix}/{d}" if root_posix != "." else d
            if _is_ignored(dir_posix, d, patterns):
                skipped_dirs += 1
            else:
                keep.append(d)
        dirs[:] = keep  # mutate in-place — os.walk respects this

        # ── Ensure destination directory exists ───────────────────────────────
        if root_posix != ".":
            dest_dir = build_dir / root_rel
            dest_dir.mkdir(parents=True, exist_ok=True)

        # ── Copy individual files ─────────────────────────────────────────────
        for filename in files:
            spinner.tick()

            file_posix = f"{root_posix}/{filename}" if root_posix != "." else filename

            if _is_ignored(file_posix, filename, patterns):
                skipped_files += 1
                continue

            src = root_path / filename
            dst = build_dir / root_rel / filename
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            copied += 1

    spinner.done(success=True)

    dir_word = "directory" if skipped_dirs == 1 else "directories"
    print_success(
        f"Copied {copied} files  "
        f"({skipped_dirs} {dir_word} + {skipped_files} file(s) ignored)"
    )
    return copied
