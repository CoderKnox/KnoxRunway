"""
Deploy Config - Parses and validates the .server/config.yaml configuration file.
Converts environment variable placeholders like ${VAR_NAME} at runtime.
"""

import os
import re
from pathlib import Path
from typing import Any

import yaml

from core.console import print_error, print_warning
from core.runtime import resolve_runtime


# ─── Exceptions ───────────────────────────────────────────────────────────────

class DeployConfigError(Exception):
    """Raised when a .server/config.yaml is invalid or missing required fields."""
    pass


# ─── Environment Variable Resolver ────────────────────────────────────────────

_ENV_PATTERN = re.compile(r"\$\{([^}]+)\}")


def _resolve_env_vars(value: Any) -> Any:
    """
    Recursively resolve ${VAR_NAME} placeholders in config values.
    Reads from the OS environment. Warns if a variable is missing.
    """
    if isinstance(value, str):
        def replacer(match):
            var_name = match.group(1)
            env_val = os.environ.get(var_name)
            if env_val is None:
                print_warning(f"Environment variable '{var_name}' not set — leaving placeholder.")
                return match.group(0)
            return env_val
        return _ENV_PATTERN.sub(replacer, value)
    elif isinstance(value, dict):
        return {k: _resolve_env_vars(v) for k, v in value.items()}
    elif isinstance(value, list):
        return [_resolve_env_vars(item) for item in value]
    return value


# ─── Config Model ─────────────────────────────────────────────────────────────

class DeployConfig:
    """
    Represents a parsed and validated .server/config.yaml configuration.
    All fields are accessed as typed properties.
    """

    REQUIRED_FIELDS = ["PROJECT_NAME", "APP", "BUILD", "RUNTIME", "PROCESS"]

    def __init__(self, raw: dict):
        self._raw = _resolve_env_vars(raw)
        self._validate()

    # ─── Validation ───────────────────────────────────────────────────────────

    def _validate(self):
        for field in self.REQUIRED_FIELDS:
            if field not in self._raw:
                raise DeployConfigError(
                    f"Missing required field '{field}' in .server/config.yaml"
                )
        app_cfg = self._raw.get("APP", {})
        runtime = resolve_runtime(app_cfg)
        # Validate APP sub-keys (runtime-aware)
        app_required = ["framework", "entrypoint"]
        if runtime == "python":
            app_required.extend(["interface", "application"])
        for sub in app_required:
            if sub not in app_cfg:
                raise DeployConfigError(
                    f"Missing required APP.{sub} in .server/config.yaml"
                )
        # Validate PROCESS sub-keys
        for sub in ["manager", "worker_count"]:
            if sub not in self._raw.get("PROCESS", {}):
                raise DeployConfigError(
                    f"Missing required PROCESS.{sub} in .server/config.yaml"
                )

    # ─── Project ──────────────────────────────────────────────────────────────

    @property
    def project_name(self) -> str:
        return self._raw["PROJECT_NAME"]

    # ─── APP ──────────────────────────────────────────────────────────────────

    @property
    def app(self) -> dict:
        return self._raw["APP"]

    @property
    def framework(self) -> str:
        return self.app["framework"]

    @property
    def entrypoint(self) -> str:
        return self.app["entrypoint"]

    @property
    def interface(self) -> str:
        return self.app.get("interface", "wsgi")

    @property
    def application(self) -> str:
        return self.app.get("application", "")

    @property
    def runtime(self) -> str:
        return resolve_runtime(self.app)

    # ─── ENV ──────────────────────────────────────────────────────────────────

    @property
    def env_vars(self) -> dict:
        return self._raw.get("ENV", {})

    # ─── BUILD ────────────────────────────────────────────────────────────────

    @property
    def requirements_file(self) -> str:
        return self._raw["BUILD"].get("requirements_file", "requirements.txt")

    @property
    def package_file(self) -> str:
        return self._raw["BUILD"].get("package_file", "package.json")

    @property
    def package_manager(self) -> str:
        return str(self._raw["BUILD"].get("package_manager", "npm")).strip().lower()

    # ─── RUNTIME ──────────────────────────────────────────────────────────────

    @property
    def host(self) -> str:
        return self._raw["RUNTIME"].get("host", "127.0.0.1")

    @host.setter
    def host(self, value: str):
        self._raw["RUNTIME"]["host"] = value

    @property
    def port(self) -> int:
        return int(self._raw["RUNTIME"].get("port", 8000))

    @port.setter
    def port(self, value: int):
        self._raw["RUNTIME"]["port"] = value

    # ─── PROCESS ──────────────────────────────────────────────────────────────

    @property
    def process(self) -> dict:
        return self._raw["PROCESS"]

    @property
    def manager(self) -> str:
        return self.process["manager"]

    @property
    def worker_type(self) -> str | None:
        return self.process.get("worker_type")

    @property
    def worker_count(self) -> int:
        return int(self.process.get("worker_count", 2))

    @property
    def threads(self) -> int:
        return int(self.process.get("threads", 1))

    @property
    def timeout(self) -> int:
        return int(self.process.get("timeout_seconds", 30))

    # ─── NGINX ────────────────────────────────────────────────────────────────

    @property
    def nginx(self) -> dict | None:
        return self._raw.get("NGINX")

    @property
    def domain(self) -> str | None:
        if self.nginx:
            return self.nginx.get("domain")
        return None

    @property
    def nginx_port(self) -> int:
        if self.nginx:
            return int(self.nginx.get("port", 80))
        return 80

    @property
    def upstream_servers(self) -> list[str]:
        if self.nginx:
            lb = self.nginx.get("load_balancer", {})
            return lb.get("upstreams", [])
        return []

    @property
    def lb_method(self) -> str:
        if self.nginx:
            lb = self.nginx.get("load_balancer", {})
            return lb.get("method", "round_robin")
        return "round_robin"

    # ─── PATHS ────────────────────────────────────────────────────────────────

    @property
    def static_dir(self) -> str:
        return self._raw.get("PATHS", {}).get("static_dir", "/static")

    @property
    def static_root(self) -> str:
        return self._raw.get("PATHS", {}).get("static_root", "staticfiles")

    @property
    def media_dir(self) -> str:
        return self._raw.get("PATHS", {}).get("media_dir", "/media")

    @property
    def media_root(self) -> str:
        return self._raw.get("PATHS", {}).get("media_root", "media")

    # ─── LIFECYCLE ────────────────────────────────────────────────────────────

    @property
    def pre_start_commands(self) -> list[str]:
        return self._raw.get("LIFECYCLE", {}).get("pre_start_commands", [])

    # ─── HEALTH ───────────────────────────────────────────────────────────────

    @property
    def health_endpoint(self) -> str:
        return self._raw.get("HEALTH", {}).get("endpoint", "/health/")

    @property
    def health_interval(self) -> int:
        return int(self._raw.get("HEALTH", {}).get("interval_seconds", 30))

    # ─── IGNORE ───────────────────────────────────────────────────────────────

    @property
    def ignore_file(self) -> str | None:
        return self._raw.get("IGNORE_FILE")

    @property
    def env_file(self) -> str | None:
        """Optional path to a .env file (relative to build dir). Defaults to '.env'."""
        return self._raw.get("ENV_FILE", ".env")

    # ─── Display ──────────────────────────────────────────────────────────────

    def summary(self) -> dict:
        """Returns a flat dict of key config values for display."""
        return {
            "Project Name":    self.project_name,
            "Framework":       self.framework,
            "Runtime":         self.runtime,
            "Interface":       self.interface,
            "Application":     self.application,
            "Process Manager": self.manager,
            "Workers":         f"{self.worker_count} × {self.threads} thread(s)",
            "Bind Address":    f"{self.host}:{self.port}",
            "Requirements":    self.requirements_file,
            "Domain":          self.domain or "—",
            "Upstreams":       ", ".join(self.upstream_servers) or "—",
        }


# ─── Loader ───────────────────────────────────────────────────────────────────

def load_deploy_config(project_dir: Path) -> DeployConfig:
    """
    Find and parse .server/config.yaml inside the given project directory.
    Raises DeployConfigError if the file is not found or is malformed.
    """
    config_path = project_dir / ".server/config.yaml"
    if not config_path.exists():
        raise DeployConfigError(
            f".server/config.yaml not found in: {project_dir}\n"
            "Make sure a .server/config.yaml exists at the project root."
        )

    try:
        with config_path.open("r", encoding="utf-8") as f:
            raw = yaml.safe_load(f)
    except yaml.YAMLError as exc:
        raise DeployConfigError(f"Failed to parse .server/config.yaml: {exc}") from exc

    if not isinstance(raw, dict):
        raise DeployConfigError(".server/config.yaml must be a YAML mapping (key: value) at the root level.")

    return DeployConfig(raw)
