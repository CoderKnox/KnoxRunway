"""
Server Service — Starts, stops, and manages ASGI/WSGI server processes.
Supports gunicorn, uvicorn, and daphne with per-port worker overrides.
"""

import subprocess
import sys
from pathlib import Path

from core.config import DeployConfig
from core.console import print_cmd, print_step, print_success, print_warning


# ─── Command Builders ─────────────────────────────────────────────────────────

def _venv_python(build_dir: Path) -> Path:
    """Return path to venv python executable."""
    if sys.platform == "win32":
        return build_dir / ".venv" / "Scripts" / "python.exe"
    return build_dir / ".venv" / "bin" / "python"


def _check_venv(build_dir: Path, config: DeployConfig = None):
    """Verify the venv exists AND the server package is installed. Raises RuntimeError if not."""
    if config and config.runtime != "python":
        raise RuntimeError(
            f"Runtime '{config.runtime}' is not supported by the current server manager layer yet.\n"
            "This service is structured for extension; add a runtime-specific server adapter to enable it."
        )

    python = _venv_python(build_dir)
    if not python.exists():
        raise RuntimeError(
            f"Virtual environment (.venv) not found.\n"
            "Please go to the 'Environment' tab and click 'Reset Environment' to create it,\n"
            "then run the deploy pipeline again to install packages."
        )

    # Also verify the server package (uvicorn/gunicorn/daphne) is installed
    if config:
        manager = config.manager.lower()
        import subprocess as _sp
        result = _sp.run(
            [str(python), "-c", f"import {manager}"],
            capture_output=True, text=True,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"Package '{manager}' is not installed in the virtual environment.\n"
                f"Please go to the 'Environment' tab and reinstall requirements, or\n"
                f"run the full deploy pipeline from the Overview screen."
            )


def _gunicorn_cmd(build_dir: Path, config: DeployConfig) -> list[str]:
    # Use 'python -m gunicorn' to avoid Windows pyvenv.cfg lookup failure
    python = str(_venv_python(build_dir))
    cmd = [
        python, "-m", "gunicorn", config.application,
        f"--workers={config.worker_count}", f"--threads={config.threads}",
        f"--timeout={config.timeout}", f"--bind={config.host}:{config.port}",
        "--access-logfile=-", "--error-logfile=-", "--log-level=info",
    ]
    if config.worker_type:
        cmd += [f"--worker-class={config.worker_type}"]
    return cmd


def _uvicorn_cmd(build_dir: Path, config: DeployConfig) -> list[str]:
    # Use 'python -m uvicorn' to avoid Windows pyvenv.cfg lookup failure
    python = str(_venv_python(build_dir))
    
    worker_count = config.worker_count
    if sys.platform == "win32" and worker_count > 1:
        print_warning(f"Uvicorn multiprocessing is unstable on Windows (WinError 10022). Coercing worker_count from {worker_count} to 1.")
        worker_count = 1

    return [
        python, "-m", "uvicorn", config.application,
        f"--host={config.host}", f"--port={config.port}",
        f"--workers={worker_count}", "--log-level=info",
    ]


def _daphne_cmd(build_dir: Path, config: DeployConfig) -> list[str]:
    # Use 'python -m daphne' to avoid Windows pyvenv.cfg lookup failure
    python = str(_venv_python(build_dir))
    return [
        python, "-m", "daphne",
        "-b", config.host, "-p", str(config.port), config.application
    ]


# ─── Public API ───────────────────────────────────────────────────────────────

def build_server_cmd(build_dir: Path, config: DeployConfig) -> list[str]:
    """Build the server command list based on the configured manager."""
    manager = config.manager.lower()
    if manager == "gunicorn":
        return _gunicorn_cmd(build_dir, config)
    elif manager == "uvicorn":
        return _uvicorn_cmd(build_dir, config)
    elif manager == "daphne":
        return _daphne_cmd(build_dir, config)
    else:
        raise ValueError(f"Unsupported process manager: '{manager}'")


def start_server(build_dir: Path, config: DeployConfig, env: dict) -> subprocess.Popen:
    """Start the server process. Returns the Popen handle."""
    _check_venv(build_dir, config)
    cmd = build_server_cmd(build_dir, config)
    print_step(f"Starting '{config.manager}' server...")
    print_cmd(" ".join(cmd))
    print()

    proc = subprocess.Popen(
        cmd, cwd=str(build_dir), env=env,
        stdout=None, stderr=None, text=True,
    )
    return proc


def start_server_captured(build_dir: Path, config: DeployConfig, env: dict) -> subprocess.Popen:
    """Start the server process with captured stdout for UI piping."""
    _check_venv(build_dir, config)
    cmd = build_server_cmd(build_dir, config)
    proc = subprocess.Popen(
        cmd, cwd=str(build_dir), env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, bufsize=1, universal_newlines=True,
    )
    return proc
