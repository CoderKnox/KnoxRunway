"""
CLI Orchestrator - The main interactive deployment pipeline.
Coordinates all deployment stages from user input to server start.
"""

import signal
import sys
import time
from pathlib import Path

from core.config import DeployConfigError, load_deploy_config
from core.console import (
    confirm,
    print_banner,
    print_config_table,
    print_deployment_summary,
    print_error,
    print_info,
    print_section,
    print_step,
    print_success,
    print_warning,
    prompt,
)
from tools.builder.service import copy_project_files, prepare_build_dir
from tools.environment.service import (
    build_runtime_env,
    create_virtual_env,
    install_requirements,
)
from tools.lifecycle.service import run_lifecycle_commands
from tools.nginx.service import generate_nginx_config
from tools.server.service import start_server


# ─── Deployment Pipeline ──────────────────────────────────────────────────────

class DeploymentCLI:
    """
    Main CLI class that orchestrates the full deployment pipeline:

    1.  Ask for project path
    2.  Load & validate .server/config.yaml
    3.  Show config summary & confirm
    4.  Copy files to .builds/<project_name>
    5.  Create virtual environment
    6.  Install requirements
    7.  Set up environment variables
    8.  Run lifecycle pre-start commands
    9.  Generate nginx config (if applicable)
    10. Start ASGI/WSGI server
    """

    def __init__(self):
        self._server_proc = None

    # ─── Signal Handling ──────────────────────────────────────────────────────

    def _setup_signals(self):
        """Register SIGINT/SIGTERM handlers for graceful shutdown."""
        def shutdown(signum, frame):
            print()
            print_warning("Interrupt received — shutting down server...")
            if self._server_proc:
                self._server_proc.terminate()
                try:
                    self._server_proc.wait(timeout=10)
                except Exception:
                    self._server_proc.kill()
            print_info("Server stopped. Goodbye.")
            sys.exit(0)

        signal.signal(signal.SIGINT, shutdown)
        if hasattr(signal, "SIGTERM"):
            signal.signal(signal.SIGTERM, shutdown)

    # ─── Stage 1: Get Project Path ────────────────────────────────────────────

    def _ask_project_path(self) -> Path:
        print_section("Project Source", icon="📁")
        print_info("Enter the absolute path to your project (where .server/config.yaml lives).")
        print()

        while True:
            raw = prompt("Project path")
            if not raw:
                print_error("Path cannot be empty.")
                continue

            path = Path(raw.strip().strip('"').strip("'"))
            if not path.exists():
                print_error(f"Path does not exist: {path}")
                retry = confirm("Try a different path?", default=True)
                if not retry:
                    sys.exit(1)
                continue

            if not path.is_dir():
                print_error(f"Path is not a directory: {path}")
                continue

            return path.resolve()

    # ─── Stage 2: Load Config ─────────────────────────────────────────────────

    def _load_config(self, project_dir: Path):
        print_section("Loading Configuration", icon="📄")
        print_step(f"Looking for .server/config.yaml in: {project_dir}")

        try:
            config = load_deploy_config(project_dir)
            print_success(f".server/config.yaml loaded for project: {config.project_name}")
            return config
        except DeployConfigError as e:
            print_error(str(e))
            sys.exit(1)

    # ─── Stage 3: Confirm Config ──────────────────────────────────────────────

    def _confirm_config(self, config) -> bool:
        print_section("Configuration Summary", icon="📋")
        print_config_table(config.summary())

        return confirm("Proceed with deployment?", default=True)

    # ─── Stage 4: Copy Files ──────────────────────────────────────────────────

    def _copy_files(self, project_dir: Path, config) -> Path:
        print_section("Copying Project Files", icon="📦")
        print_step(f"Source:      {project_dir}")

        # CLI deployments are full rebuilds by design.
        build_dir = prepare_build_dir(config.project_name, force_rebuild=True)
        print_step(f"Destination: {build_dir}")

        copy_project_files(project_dir, build_dir, config)
        return build_dir

    # ─── Stage 5: Virtual Environment ────────────────────────────────────────

    def _setup_venv(self, build_dir: Path, config):
        print_section("Virtual Environment", icon="🐍")
        create_virtual_env(build_dir, config)

    # ─── Stage 6: Install Requirements ───────────────────────────────────────

    def _install_deps(self, build_dir: Path, config):
        print_section("Installing Dependencies", icon="📥")
        try:
            install_requirements(build_dir, config)
        except FileNotFoundError as e:
            print_error(str(e))
            sys.exit(1)
        except RuntimeError as e:
            print_error(str(e))
            sys.exit(1)

    # ─── Stage 7: Environment Variables ──────────────────────────────────────

    def _setup_env(self, config, build_dir: Path) -> dict:
        print_section("Runtime Environment Variables", icon="🔐")
        env = build_runtime_env(config, build_dir=build_dir)
        print_success("Environment variables configured.")
        return env

    # ─── Stage 8: Lifecycle Commands ─────────────────────────────────────────

    def _run_lifecycle(self, build_dir: Path, config, env: dict):
        print_section("Lifecycle Pre-Start Commands", icon="⚙️")
        try:
            run_lifecycle_commands(build_dir, config, env)
        except RuntimeError as e:
            print_error(str(e))
            sys.exit(1)

    # ─── Stage 9: Nginx Config ────────────────────────────────────────────────

    def _generate_nginx(self, build_dir: Path, config):
        print_section("Nginx Configuration", icon="🌐")
        nginx_path = generate_nginx_config(build_dir, config)
        if nginx_path:
            print_info(f"Place this file at: /etc/nginx/sites-available/{config.project_name}.conf")
            print_info("Then run: sudo nginx -t && sudo systemctl reload nginx")

    # ─── Stage 10: Start Server ───────────────────────────────────────────────

    def _start_server(self, build_dir: Path, config, env: dict):
        print_section("Starting Server", icon="🚀")
        try:
            self._server_proc = start_server(build_dir, config, env)
        except (ValueError, FileNotFoundError) as e:
            print_error(str(e))
            sys.exit(1)

    # ─── Main Entry ───────────────────────────────────────────────────────────

    def run(self):
        """Execute the full deployment pipeline."""
        print_banner()
        self._setup_signals()

        # ── Stage 1: Collect project path ─────────────────────────────────────
        project_dir = self._ask_project_path()

        # ── Stage 2: Load and parse .server/config.yaml ───────────────────────────────
        config = self._load_config(project_dir)

        # ── Stage 3: Show config and confirm ──────────────────────────────────
        if not self._confirm_config(config):
            print_warning("Deployment cancelled by user.")
            sys.exit(0)

        start_time = time.time()

        # ── Stage 4: Copy project files ────────────────────────────────────────
        build_dir = self._copy_files(project_dir, config)

        # ── Stage 5: Create virtual environment ───────────────────────────────
        self._setup_venv(build_dir, config)

        # ── Stage 6: Install requirements ─────────────────────────────────────
        self._install_deps(build_dir, config)

        # ── Stage 7: Environment variables ────────────────────────────────────
        env = self._setup_env(config, build_dir)

        # ── Stage 8: Lifecycle commands ────────────────────────────────────────
        self._run_lifecycle(build_dir, config, env)

        # ── Stage 9: Nginx config ──────────────────────────────────────────────
        self._generate_nginx(build_dir, config)

        # ── Stage 10: Start server ─────────────────────────────────────────────
        self._start_server(build_dir, config, env)

        elapsed = time.time() - start_time

        # ── Final Summary ────────────────────────────────────────────────────
        print_deployment_summary(
            project_name=config.project_name,
            build_dir=str(build_dir),
            port=config.port,
            host=config.host,
        )

        print_info(f"Total deployment time: {elapsed:.1f}s")
        print_info(f"Health check endpoint: http://{config.host}:{config.port}{config.health_endpoint}")
        print_info("Press Ctrl+C to stop the server.")
        print()

        # ── Wait for server process ────────────────────────────────────────────
        if self._server_proc:
            self._server_proc.wait()
