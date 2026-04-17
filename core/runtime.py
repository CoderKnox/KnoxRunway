"""
Runtime profiles and helpers.

This module centralizes language/runtime-specific behavior so features can
scale beyond Python (for example Node.js) without scattering conditionals
across UI and services.
"""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class RuntimeProfile:
    key: str
    display_name: str
    env_dir_name: str
    supports_python_package_tools: bool


RUNTIME_PROFILES = {
    "python": RuntimeProfile(
        key="python",
        display_name="Python",
        env_dir_name=".venv",
        supports_python_package_tools=True,
    ),
    "nodejs": RuntimeProfile(
        key="nodejs",
        display_name="Node.js",
        env_dir_name="node_modules",
        supports_python_package_tools=False,
    ),
}

_RUNTIME_ALIASES = {
    "python": "python",
    "py": "python",
    "django": "python",
    "fastapi": "python",
    "flask": "python",
    "node": "nodejs",
    "nodejs": "nodejs",
    "nextjs": "nodejs",
    "express": "nodejs",
}


def normalize_runtime(runtime: str | None) -> str:
    if not runtime:
        return "python"
    key = str(runtime).strip().lower()
    return _RUNTIME_ALIASES.get(key, "python")


def infer_runtime_from_framework(framework: str | None) -> str:
    return normalize_runtime(framework)


def resolve_runtime(app_config: dict | None) -> str:
    if not isinstance(app_config, dict):
        return "python"
    explicit = app_config.get("runtime")
    if explicit:
        return normalize_runtime(explicit)
    return infer_runtime_from_framework(app_config.get("framework"))


def get_runtime_profile(runtime: str | None) -> RuntimeProfile:
    return RUNTIME_PROFILES[normalize_runtime(runtime)]


def runtime_env_path(root: Path, runtime: str | None) -> Path:
    profile = get_runtime_profile(runtime)
    return root / profile.env_dir_name
