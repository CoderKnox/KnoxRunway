"""
Environment Service - Runtime-aware environment and dependency management.
"""

import os
import subprocess
import sys
from pathlib import Path
from typing import Optional

from core.config import DeployConfig
from core.console import Spinner, print_cmd, print_info, print_step, print_success, print_warning
from core.runtime import get_runtime_profile, runtime_env_path


def _run(cmd: list[str], cwd: Path, env: dict | None = None, stream: bool = True) -> int:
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
                print(f"       |  {line}")
    proc.wait()
    return proc.returncode


def _runtime_key(config: DeployConfig | None) -> str:
    return config.runtime if config else "python"


def _venv_python(build_dir: Path) -> Path:
    if sys.platform == "win32":
        return build_dir / ".venv" / "Scripts" / "python.exe"
    return build_dir / ".venv" / "bin" / "python"


def _venv_pip_cmd(build_dir: Path) -> list[str]:
    return [str(_venv_python(build_dir)), "-m", "pip"]


def _venv_scripts_dir(build_dir: Path) -> Path:
    if sys.platform == "win32":
        return build_dir / ".venv" / "Scripts"
    return build_dir / ".venv" / "bin"


def activate_venv_in_env(
    build_dir: Path,
    env: dict,
    config: DeployConfig | None = None,
) -> dict:
    runtime = _runtime_key(config)
    if runtime != "python":
        return env

    venv_dir = (build_dir / ".venv").resolve()
    scripts = _venv_scripts_dir(build_dir)
    old_path = env.get("PATH", "")

    env["VIRTUAL_ENV"] = str(venv_dir)
    env["PATH"] = str(scripts) + os.pathsep + old_path
    env.pop("PYTHONHOME", None)

    print_info(f"Venv activated: {venv_dir}")
    print_info(f"PATH prefix:    {scripts}")
    return env


def create_virtual_env(build_dir: Path, config: DeployConfig | None = None) -> Path:
    runtime = _runtime_key(config)
    profile = get_runtime_profile(runtime)
    env_dir = runtime_env_path(build_dir, runtime)

    if runtime != "python":
        print_info(
            f"{profile.display_name} runtime detected - "
            "dependency install will create runtime artifacts."
        )
        return env_dir

    if runtime == "python":
        if env_dir.exists() and (env_dir / "pyvenv.cfg").exists():
            print_info(f"{profile.env_dir_name} already exists and is valid - skipping creation.")
            return env_dir
        elif env_dir.exists():
            print_info(f"{profile.env_dir_name} exists but appears broken (missing pyvenv.cfg). Recreating...")
            import shutil
            shutil.rmtree(env_dir, ignore_errors=True)
    else:
        if env_dir.exists():
            print_info(f"{profile.env_dir_name} already exists - skipping creation.")
            return env_dir

    spinner = Spinner("Creating virtual environment (.venv)...")
    spinner.tick()
    ret = _run([sys.executable, "-m", "venv", ".venv"], cwd=build_dir, stream=False)
    spinner.done(success=(ret == 0))

    if ret != 0:
        raise RuntimeError("Failed to create virtual environment.")
    print_success(f"Virtual environment created at: {env_dir}")
    return env_dir


def install_requirements(build_dir: Path, config: DeployConfig) -> None:
    runtime = _runtime_key(config)
    if runtime == "nodejs":
        package_file = build_dir / config.package_file
        if not package_file.exists():
            raise FileNotFoundError(f"Node package file not found: {package_file}")

        manager = config.package_manager
        if manager not in ("npm", "pnpm", "yarn"):
            raise ValueError(
                f"Unsupported package manager '{manager}'. "
                "Supported: npm, pnpm, yarn."
            )

        print_step(
            f"Installing Node dependencies via {manager} "
            f"(from {config.package_file})"
        )
        if manager == "npm":
            cmd = [manager, "ci"] if (build_dir / "package-lock.json").exists() else [manager, "install"]
        elif manager == "pnpm":
            cmd = (
                [manager, "install", "--frozen-lockfile"]
                if (build_dir / "pnpm-lock.yaml").exists()
                else [manager, "install"]
            )
        else:
            cmd = (
                [manager, "install", "--frozen-lockfile"]
                if (build_dir / "yarn.lock").exists()
                else [manager, "install"]
            )

        ret = _run(cmd, cwd=build_dir)
        if ret != 0:
            raise RuntimeError(f"{manager} install failed with exit code {ret}.")
        print_success("Node dependencies installed successfully.")
        return

    pip_cmd = _venv_pip_cmd(build_dir)
    req_path = build_dir / config.requirements_file

    if not req_path.exists():
        raise FileNotFoundError(f"Requirements file not found: {req_path}")

    print_step(f"Installing requirements from: {config.requirements_file}")
    _run([*pip_cmd, "install", "--upgrade", "pip", "-q"], cwd=build_dir, stream=False)
    ret = _run([*pip_cmd, "install", "-r", str(req_path)], cwd=build_dir)

    if ret != 0:
        raise RuntimeError(f"pip install failed with exit code {ret}.")
    print_success("Requirements installed successfully.")


_SENSITIVE = ("secret", "key", "password", "token", "pass")


def _is_sensitive(key: str) -> bool:
    return any(s in key.lower() for s in _SENSITIVE)


def _display(key: str, value: str, source: str) -> None:
    masked = "****" if _is_sensitive(key) else value
    print_info(f"  {source:<6}  {key} = {masked}")


def load_dotenv_file(env_path: Path) -> dict:
    result = {}
    if not env_path.exists():
        return result
    with env_path.open("r", encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, raw_val = line.partition("=")
            key = key.strip()
            val = raw_val.strip()
            if len(val) >= 2 and val[0] in ('"', "'") and val[-1] == val[0]:
                val = val[1:-1]
            elif " #" in val:
                val = val[:val.index(" #")].rstrip()
            if key:
                result[key] = val
    return result


def build_runtime_env(config: DeployConfig, build_dir: Optional[Path] = None) -> dict:
    env = dict(os.environ)

    print_info("Source: .server/config.yaml ENV block")
    for key, value in config.env_vars.items():
        str_val = str(value)
        env[key] = str_val
        _display(key, str_val, "yaml")

    env_file_path: Optional[Path] = None
    if config.env_file and build_dir:
        env_file_path = build_dir / config.env_file

    if env_file_path and env_file_path.exists():
        print_info(f"Source: .env file ({env_file_path.name})  <- overrides yaml")
        dotenv = load_dotenv_file(env_file_path)
        for key, value in dotenv.items():
            env[key] = value
            _display(key, value, ".env")
        print_success(f"Loaded {len(dotenv)} variable(s) from {env_file_path}")
    else:
        print_warning("No .env file found in build directory.")

    if build_dir:
        activate_venv_in_env(build_dir, env, config=config)

    return env

