"""
Lifecycle Service — Executes pre-start commands (migrations, collectstatic, etc.)
"""

import os
import shlex
import subprocess
import sys
from pathlib import Path

from core.config import DeployConfig
from core.console import print_cmd, print_info, print_step, print_success


def _venv_python(build_dir: Path) -> Path:
    if sys.platform == "win32":
        return build_dir / ".venv" / "Scripts" / "python.exe"
    return build_dir / ".venv" / "bin" / "python"


def _venv_scripts_dir(build_dir: Path) -> Path:
    if sys.platform == "win32":
        return build_dir / ".venv" / "Scripts"
    return build_dir / ".venv" / "bin"


def _run(cmd: list[str], cwd: Path, env: dict | None = None) -> int:
    print_cmd(" ".join(cmd))
    merged_env = {**os.environ, **(env or {})}
    proc = subprocess.Popen(
        cmd, cwd=str(cwd), env=merged_env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace",
    )
    if proc.stdout:
        for line in proc.stdout:
            line = line.rstrip()
            if line:
                print(f"       │  {line}")
    proc.wait()
    return proc.returncode


def _parse_command(cmd_str: str) -> list[str]:
    """Parse a shell-like command string while preserving quoted arguments."""
    parts = shlex.split(cmd_str, posix=(sys.platform != "win32"))
    if sys.platform == "win32":
        normalized = []
        for arg in parts:
            if len(arg) >= 2 and arg[0] == arg[-1] and arg[0] in ("'", '"'):
                normalized.append(arg[1:-1])
            else:
                normalized.append(arg)
        parts = normalized
    if not parts:
        raise ValueError("Lifecycle command is empty.")
    return parts


def run_lifecycle_commands(build_dir: Path, config: DeployConfig, env: dict) -> None:
    """Execute all pre_start_commands defined in LIFECYCLE section."""
    commands = config.pre_start_commands
    if not commands:
        print_info("No pre-start lifecycle commands defined.")
        return

    python = _venv_python(build_dir)
    total = len(commands)

    for idx, cmd_str in enumerate(commands, start=1):
        print_step(cmd_str, step_num=idx, total=total)
        parts = _parse_command(cmd_str)

        if parts and parts[0] == "python":
            # Replace 'python' with venv python — avoids pyvenv.cfg issue on Windows
            parts[0] = str(python)

        ret = _run(parts, cwd=build_dir, env=env)
        if ret != 0:
            raise RuntimeError(
                f"Lifecycle command failed (exit {ret}): {cmd_str}\n"
                "Deployment halted."
            )

    print_success(f"All {total} lifecycle command(s) completed.")


def run_single_command(build_dir: Path, cmd_str: str, env: dict) -> int:
    """Execute a single lifecycle command. Returns exit code."""
    python = _venv_python(build_dir)
    parts = _parse_command(cmd_str)

    if parts and parts[0] == "python":
        # Replace 'python' with venv python — avoids pyvenv.cfg issue on Windows
        parts[0] = str(python)

    return _run(parts, cwd=build_dir, env=env)
