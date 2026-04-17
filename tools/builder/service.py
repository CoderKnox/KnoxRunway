"""
Builder Service — Handles copying project files to the .builds directory
while respecting the IGNORE_FILE exclusion list.
"""

import fnmatch
import os
import shutil
import stat
from pathlib import Path
from typing import List

from core.config import DeployConfig
from core.console import print_info, print_success, print_warning, Spinner

BUILDS_ROOT = Path(__file__).parent.parent.parent / ".builds"


# ─── Ignore Pattern Loading ───────────────────────────────────────────────────

def _load_ignore_patterns(project_dir: Path, ignore_file_path: str | None) -> List[str]:
    base_ignores = [
        ".server/config.yaml", ".venv", "__pycache__", "*.pyc", "*.pyo",
        ".git", ".builds", ".DS_Store", "Thumbs.db",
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

    ignore_filename = Path(ignore_file_path).name
    if ignore_filename not in lines:
        lines.append(ignore_filename)

    print_info(f"Loaded {len(lines)} custom pattern(s) from '{ignore_file_path}'")
    return base_ignores + lines


# ─── Pattern Matching ─────────────────────────────────────────────────────────

def _normalize_pattern(pat: str) -> str:
    return pat.replace("\\", "/").rstrip("/")


def _is_ignored(rel_posix: str, name: str, patterns: List[str]) -> bool:
    for raw_pattern in patterns:
        pattern = _normalize_pattern(raw_pattern)

        if "/" not in pattern and "**" not in pattern:
            if fnmatch.fnmatch(name, pattern):
                return True
            for part in rel_posix.split("/")[:-1]:
                if fnmatch.fnmatch(part, pattern):
                    return True
            continue

        if pattern.startswith("**/"):
            tail = pattern[3:]
            parts = rel_posix.split("/")
            for i in range(len(parts)):
                candidate = "/".join(parts[i:])
                if fnmatch.fnmatch(candidate, tail):
                    return True
            continue

        if fnmatch.fnmatch(rel_posix, pattern):
            return True

    return False


# ─── Public API ───────────────────────────────────────────────────────────────

def _remove_readonly(func, path, excinfo):
    """Clear the readonly bit and reattempt the removal."""
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except Exception as e:
        raise RuntimeError(f"Could not delete {path}. It may be locked or in use by another process.") from e

def prepare_build_dir(project_name: str, force_rebuild: bool = False) -> Path:
    """Create a fresh build directory under .builds/."""
    build_dir = BUILDS_ROOT / project_name
    if build_dir.exists():
        if not force_rebuild:
            raise FileExistsError(f"Project '{project_name}' already exists.")
        print_info(f"Cleaning existing build directory: {build_dir}")
        shutil.rmtree(build_dir, onerror=_remove_readonly)
    build_dir.mkdir(parents=True, exist_ok=True)
    return build_dir


def copy_project_files(project_dir: Path, build_dir: Path, config: DeployConfig) -> int:
    """Copy all project files respecting ignore patterns. Returns file count."""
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

        root_posix = root_rel.as_posix()

        keep = []
        for d in dirs:
            dir_posix = f"{root_posix}/{d}" if root_posix != "." else d
            if _is_ignored(dir_posix, d, patterns):
                skipped_dirs += 1
            else:
                keep.append(d)
        dirs[:] = keep

        if root_posix != ".":
            dest_dir = build_dir / root_rel
            dest_dir.mkdir(parents=True, exist_ok=True)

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
