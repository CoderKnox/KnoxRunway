"""
Environment Manager - Creates and manages Python virtual environments,
installs requirements, and sets up the runtime environment.
"""

import os
import subprocess
import sys
from pathlib import Path
from typing import Optional

from tools.config import DeployConfig
from tools.console import (
    Spinner,
    print_cmd,
    print_info,
    print_step,
    print_success,
    print_warning,
)


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _run(cmd: list[str], cwd: Path, env: dict | None = None, stream: bool = True) -> int:
    """
    Run a subprocess command with optional streaming output.
    Returns exit code.
    """
    print_cmd(" ".join(cmd))

    merged_env = {**os.environ, **(env or {})}
    proc = subprocess.Popen(
        cmd,
        cwd=str(cwd),
        env=merged_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    if stream and proc.stdout:
        for line in proc.stdout:
            line = line.rstrip()
            if line:
                print(f"       │  {line}")

    proc.wait()
    return proc.returncode


def _venv_python(build_dir: Path) -> Path:
    """Return the path to the Python executable inside the venv."""
    if sys.platform == "win32":
        return build_dir / ".venv" / "Scripts" / "python.exe"
    return build_dir / ".venv" / "bin" / "python"


def _venv_pip(build_dir: Path) -> Path:
    """Return the path to pip inside the venv."""
    if sys.platform == "win32":
        return build_dir / ".venv" / "Scripts" / "pip.exe"
    return build_dir / ".venv" / "bin" / "pip"


def _venv_scripts_dir(build_dir: Path) -> Path:
    """Return the Scripts (Windows) or bin (Unix) directory of the venv."""
    if sys.platform == "win32":
        return build_dir / ".venv" / "Scripts"
    return build_dir / ".venv" / "bin"


# ─── Venv Activation ─────────────────────────────────────────────────────────

def activate_venv_in_env(build_dir: Path, env: dict) -> dict:
    """
    Simulate 'source .venv/bin/activate' inside an env dict without
    spawning a shell. Mutates and returns the env with:

      - VIRTUAL_ENV      → absolute path to the .venv directory
      - PATH             → venv Scripts/bin prepended (highest priority)
      - PYTHONHOME       → removed (avoids stdlib conflicts)

    This ensures every subprocess (including Django management commands
    and gunicorn workers) uses the venv's Python and installed packages.
    """
    venv_dir   = (build_dir / ".venv").resolve()
    scripts    = _venv_scripts_dir(build_dir)
    path_sep   = os.pathsep  # ';' on Windows, ':' on Unix
    old_path   = env.get("PATH", "")

    env["VIRTUAL_ENV"] = str(venv_dir)
    env["PATH"]        = str(scripts) + path_sep + old_path
    env.pop("PYTHONHOME", None)   # must be unset — conflicts with venv

    print_info(f"Venv activated: {venv_dir}")
    print_info(f"PATH prefix:    {scripts}")
    return env


# ─── Virtual Environment ──────────────────────────────────────────────────────

def create_virtual_env(build_dir: Path) -> Path:
    """
    Create a Python virtual environment at build_dir/.venv using
    `python -m venv .venv`. Returns the path to the venv.
    """
    venv_dir = build_dir / ".venv"

    if venv_dir.exists():
        print_info(".venv already exists — skipping creation.")
        return venv_dir

    spinner = Spinner("Creating virtual environment (.venv)...")
    spinner.tick()

    ret = _run(
        [sys.executable, "-m", "venv", ".venv"],
        cwd=build_dir,
        stream=False,
    )
    spinner.done(success=(ret == 0))

    if ret != 0:
        raise RuntimeError("Failed to create virtual environment. See output above.")

    print_success(f"Virtual environment created at: {venv_dir}")
    return venv_dir


def install_requirements(build_dir: Path, config: DeployConfig) -> None:
    """
    Install project requirements into the venv using pip.
    Uses the requirements_file defined in .server/config.yaml BUILD section.
    """
    pip = _venv_pip(build_dir)
    req_path = build_dir / config.requirements_file

    if not req_path.exists():
        raise FileNotFoundError(
            f"Requirements file not found: {req_path}\n"
            f"Expected at: {config.requirements_file} (relative to project root)"
        )

    print_step(f"Installing requirements from: {config.requirements_file}")

    # Upgrade pip first (silently)
    _run(
        [str(pip), "install", "--upgrade", "pip", "-q"],
        cwd=build_dir,
        stream=False,
    )

    # Install project requirements
    ret = _run(
        [str(pip), "install", "-r", str(req_path)],
        cwd=build_dir,
    )

    if ret != 0:
        raise RuntimeError(
            f"pip install failed with exit code {ret}. "
            "Check the output above for errors."
        )

    print_success("Requirements installed successfully.")


# ─── .env File Loader ────────────────────────────────────────────────────────

_SENSITIVE = ("secret", "key", "password", "token", "pass")


def _is_sensitive(key: str) -> bool:
    lower = key.lower()
    return any(s in lower for s in _SENSITIVE)


def _display(key: str, value: str, source: str) -> None:
    masked = "****" if _is_sensitive(key) else value
    print_info(f"  {source:<6}  {key} = {masked}")


def load_dotenv_file(env_path: Path) -> dict:
    """
    Parse a .env file and return a dict of key=value pairs.
    Supports:
      - Blank lines and # comments (skipped)
      - Optional quotes around values: KEY="value" or KEY='value'
      - Inline comments after unquoted values: KEY=val  # comment
    """
    result = {}
    if not env_path.exists():
        return result

    with env_path.open("r", encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.strip()
            # Skip comments and blank lines
            if not line or line.startswith("#") or "=" not in line:
                continue

            key, _, raw_val = line.partition("=")
            key = key.strip()
            val = raw_val.strip()

            # Strip surrounding quotes
            if len(val) >= 2 and val[0] in ('"', "'") and val[-1] == val[0]:
                val = val[1:-1]
            else:
                # Strip inline comment (e.g. KEY=value  # comment)
                if " #" in val:
                    val = val[:val.index(" #")].rstrip()

            if key:
                result[key] = val

    return result


# ─── Environment Variables ────────────────────────────────────────────────────

def build_runtime_env(config: DeployConfig, build_dir: Optional[Path] = None) -> dict:
    """
    Build the runtime environment dictionary. Priority order (highest → lowest):

      1. .env file in build_dir           ← highest (local machine overrides)
      2. .server/config.yaml ENV block
      3. OS environment                   ← lowest

    This lets operators place a .env in the build folder to override Docker
    hostnames like DB_HOST=db → DB_HOST=localhost without touching .server/config.yaml.
    """
    # Start from OS environment as the base
    env = dict(os.environ)

    # Layer 1: .server/config.yaml ENV block
    print_info("Source: .server/config.yaml ENV block")
    for key, value in config.env_vars.items():
        str_val = str(value)
        env[key] = str_val
        _display(key, str_val, "yaml")

    # Layer 2: .env file in build directory (highest priority)
    env_file_path: Optional[Path] = None

    # Check .server/config.yaml for explicit ENV_FILE path (relative to build dir)
    if hasattr(config, 'env_file') and config.env_file and build_dir:
        env_file_path = build_dir / config.env_file
    elif build_dir:
        # Auto-detect: look for .env in the build dir
        candidate = build_dir / ".env"
        if candidate.exists():
            env_file_path = candidate

    if env_file_path and env_file_path.exists():
        print_info(f"Source: .env file ({env_file_path.name})  ← overrides yaml")
        dotenv = load_dotenv_file(env_file_path)
        for key, value in dotenv.items():
            env[key] = value
            _display(key, value, ".env")
        print_success(f"Loaded {len(dotenv)} variable(s) from {env_file_path}")
    else:
        print_warning(
            "No .env file found in build directory.\n"
            "  Tip: Place a .env file next to .server/config.yaml to override DB_HOST, etc."
        )

    # Always activate the venv last so PATH is always correct
    if build_dir:
        activate_venv_in_env(build_dir, env)

    return env


# ─── Lifecycle Commands ───────────────────────────────────────────────────────

def run_lifecycle_commands(build_dir: Path, config: DeployConfig, env: dict) -> None:
    """
    Execute all pre_start_commands defined in LIFECYCLE section.
    Each command is run using the venv's Python interpreter.
    """
    commands = config.pre_start_commands
    if not commands:
        print_info("No pre-start lifecycle commands defined.")
        return

    python = _venv_python(build_dir)
    total = len(commands)

    for idx, cmd_str in enumerate(commands, start=1):
        print_step(cmd_str, step_num=idx, total=total)

        parts = cmd_str.strip().split()

        # Resolve the executable through the activated venv PATH.
        # Handles: "python", "gunicorn", "celery", or any other command.
        if parts:
            cmd_name = parts[0]
            if cmd_name == "python":
                # Always use explicit venv python — most reliable
                parts[0] = str(python)
            else:
                # Try to find the executable in the venv Scripts/bin first
                venv_exec = _venv_scripts_dir(build_dir) / (
                    cmd_name + ".exe" if sys.platform == "win32" else cmd_name
                )
                if venv_exec.exists():
                    parts[0] = str(venv_exec)
                # else: rely on activated PATH in env to find it

        ret = _run(parts, cwd=build_dir, env=env)

        if ret != 0:
            raise RuntimeError(
                f"Lifecycle command failed (exit {ret}): {cmd_str}\n"
                "Deployment halted. Fix the error above and retry."
            )

    print_success(f"All {total} lifecycle command(s) completed.")
