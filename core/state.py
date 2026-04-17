"""
State Manager — Persistent project registry stored in .builds/projects.json.
Tracks project metadata, worker ports, and per-tool status.
"""

import json
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional


class StateManager:
    """Manages the UI configuration state stored in .builds/projects.json"""

    def __init__(self):
        self.root_dir = Path(__file__).parent.parent
        self.builds_dir = self.root_dir / ".builds"
        self.db_path = self.builds_dir / "projects.json"

        self.builds_dir.mkdir(parents=True, exist_ok=True)
        if not self.db_path.exists():
            self._save([])

    # ─── Private I/O ──────────────────────────────────────────────────────────

    def _load(self) -> List[Dict[str, Any]]:
        try:
            with open(self.db_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []

    def _save(self, data: List[Dict[str, Any]]):
        with open(self.db_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)

    # ─── Public API ───────────────────────────────────────────────────────────

    def get_projects(self) -> List[Dict[str, Any]]:
        return self._load()

    def get_project(self, name: str) -> Dict[str, Any]:
        for proj in self._load():
            if proj.get("name") == name:
                return proj
        return {}

    def save_project(self, name: str, config_path: str, build_dir: str,
                     worker_ports: Optional[List[int]] = None):
        projects = self._load()
        # Update existing or add new
        existing = None
        for p in projects:
            if p.get("name") == name:
                existing = p
                break

        if existing:
            existing["config_path"] = str(config_path)
            existing["build_dir"] = str(build_dir)
            existing["updated_at"] = datetime.now().isoformat()
            if worker_ports is not None:
                existing["worker_ports"] = worker_ports
        else:
            projects.append({
                "name": name,
                "status": "Ready",
                "config_path": str(config_path),
                "build_dir": str(build_dir),
                "worker_ports": worker_ports or [],
                "tool_status": {
                    "builder": "idle",
                    "environment": "idle",
                    "server": "stopped",
                    "nginx": "idle",
                    "lifecycle": "idle",
                },
                "created_at": datetime.now().isoformat(),
                "updated_at": datetime.now().isoformat(),
            })

        self._save(projects)

    def update_tool_status(self, name: str, tool: str, status: str):
        projects = self._load()
        for p in projects:
            if p.get("name") == name:
                if "tool_status" not in p:
                    p["tool_status"] = {}
                p["tool_status"][tool] = status
                break
        self._save(projects)

    def update_worker_ports(self, name: str, ports: List[int]):
        projects = self._load()
        for p in projects:
            if p.get("name") == name:
                p["worker_ports"] = ports
                p["updated_at"] = datetime.now().isoformat()
                break
        self._save(projects)

    def delete_project(self, name: str):
        projects = self._load()
        projects = [p for p in projects if p.get("name") != name]
        self._save(projects)


state_manager = StateManager()
