"""
Overview Screen — Project health dashboard with live URL, active ports,
project info, and quick actions.
"""

from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QPushButton, QFrame, QGridLayout, QScrollArea)
from PyQt6.QtCore import pyqtSignal, Qt
from pathlib import Path
import yaml


class InfoCard(QFrame):
    """A styled card for displaying a key-value pair."""
    def __init__(self, title, value, color="#58a6ff"):
        super().__init__()
        self.setObjectName("Panel")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(4)

        t = QLabel(title)
        t.setStyleSheet(f"color: #8b949e; font-size: 11px; font-weight: 600; letter-spacing: 1px;")
        v = QLabel(str(value))
        v.setStyleSheet(f"color: {color}; font-size: 20px; font-weight: bold;")
        v.setWordWrap(True)
        v.setOpenExternalLinks(True)
        self.value_label = v

        layout.addWidget(t)
        layout.addWidget(v)

    def set_value(self, value, color=None):
        self.value_label.setText(str(value))
        if color:
            self.value_label.setStyleSheet(f"color: {color}; font-size: 20px; font-weight: bold;")


class OverviewScreen(QWidget):
    quick_action = pyqtSignal(str)  # action name

    def __init__(self):
        super().__init__()
        self.project_data = None
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(20)

        # Header
        header = QLabel("📊  Overview")
        header.setObjectName("Header")
        layout.addWidget(header)

        # Top cards row
        cards_row = QHBoxLayout()
        cards_row.setSpacing(15)

        self.card_health = InfoCard("HEALTH STATUS", "● Unknown", "#8b949e")
        self.card_url = InfoCard("LIVE URL", "—", "#58a6ff")
        self.card_ports = InfoCard("ACTIVE PORTS", "0", "#d2a8ff")
        self.card_workers = InfoCard("WORKERS", "0", "#f0883e")

        cards_row.addWidget(self.card_health)
        cards_row.addWidget(self.card_url)
        cards_row.addWidget(self.card_ports)
        cards_row.addWidget(self.card_workers)
        layout.addLayout(cards_row)

        # Content: Info + Quick Actions side by side
        content = QHBoxLayout()
        content.setSpacing(15)

        # Left: Project Info
        info_frame = QFrame()
        info_frame.setObjectName("Panel")
        info_layout = QVBoxLayout(info_frame)
        info_layout.setContentsMargins(18, 14, 18, 14)

        info_header = QLabel("PROJECT INFORMATION")
        info_header.setObjectName("SectionLabel")
        info_layout.addWidget(info_header)

        self.info_grid = QGridLayout()
        self.info_grid.setSpacing(8)
        self.info_grid.setColumnStretch(1, 1)
        info_layout.addLayout(self.info_grid)
        info_layout.addStretch()

        content.addWidget(info_frame, stretch=2)

        # Right: Quick Actions + Config Summary
        right = QVBoxLayout()
        right.setSpacing(15)

        # Quick Actions
        actions_frame = QFrame()
        actions_frame.setObjectName("Panel")
        actions_layout = QVBoxLayout(actions_frame)
        actions_layout.setContentsMargins(18, 14, 18, 14)

        actions_header = QLabel("QUICK ACTIONS")
        actions_header.setObjectName("SectionLabel")
        actions_layout.addWidget(actions_header)

        actions = [
            ("🚀  Start All Servers", "start_servers", "PrimaryButton"),
            ("⚙️  Run Lifecycle", "run_lifecycle", "InfoButton"),
            ("📦  Rebuild Project", "rebuild", "InfoButton"),
            ("🔄  Reset Environment", "reset_env", "DangerButton"),
        ]
        for label, action, style in actions:
            btn = QPushButton(label)
            btn.setObjectName(style)
            btn.clicked.connect(lambda _, a=action: self.quick_action.emit(a))
            actions_layout.addWidget(btn)

        actions_layout.addStretch()
        right.addWidget(actions_frame)

        # Config Summary
        config_frame = QFrame()
        config_frame.setObjectName("Panel")
        config_layout = QVBoxLayout(config_frame)
        config_layout.setContentsMargins(18, 14, 18, 14)

        config_header = QLabel("CONFIG SUMMARY")
        config_header.setObjectName("SectionLabel")
        config_layout.addWidget(config_header)

        self.config_summary = QLabel("No config loaded.")
        self.config_summary.setObjectName("SubHeader")
        self.config_summary.setWordWrap(True)
        config_layout.addWidget(self.config_summary)
        config_layout.addStretch()

        right.addWidget(config_frame)
        content.addLayout(right, stretch=1)

        layout.addLayout(content)

    def load_project(self, project_data):
        self.project_data = project_data
        self._update_info()

    def _update_info(self):
        if not self.project_data:
            return

        data = self.project_data
        config_path = Path(data.get("config_path", "")) / ".server" / "config.yaml"

        # Parse config
        name = data.get("name", "Unknown")
        framework = "—"
        interface = "—"
        manager = "—"
        workers = 0
        port = 8000
        host = "127.0.0.1"
        domain = "—"
        upstreams = []

        if config_path.exists():
            try:
                with open(config_path, "r", encoding="utf-8") as f:
                    raw = yaml.safe_load(f)
                app = raw.get("APP", {})
                framework = app.get("framework", "—")
                interface = app.get("interface", "—")
                proc = raw.get("PROCESS", {})
                manager = proc.get("manager", "—")
                workers = proc.get("worker_count", 0)
                runtime = raw.get("RUNTIME", {})
                port = runtime.get("port", 8000)
                host = runtime.get("host", "127.0.0.1")
                nginx = raw.get("NGINX", {})
                domain = nginx.get("domain", "—")
                upstreams = nginx.get("load_balancer", {}).get("upstreams", [])
                
                # Nginx workers (worker_processes)
                nginx_workers = nginx.get("worker_processes", 1 if config_path.exists() and "NGINX" in raw else 0)
            except:
                nginx_workers = 0
                pass

        # Health
        tool_status = data.get("tool_status", {})
        server_status = tool_status.get("server", "stopped")
        if server_status == "running":
            self.card_health.set_value("● Healthy", "#3fb950")
        else:
            self.card_health.set_value("● Stopped", "#f85149")

        # Live URL
        url = f"http://{host}:{port}"
        self.card_url.set_value(f'<a href="{url}" style="color: #58a6ff; text-decoration: none;">{url}</a>')

        # Active ports
        num_ports = len(upstreams) if upstreams else 1
        self.card_ports.set_value(str(num_ports), "#d2a8ff")

        # Workers
        uv_str = f"[U] {workers}"
        ng_str = f"[N] {nginx_workers}"
        self.card_workers.set_value(f"{uv_str}  |  {ng_str}", "#f0883e")

        # Info grid
        while self.info_grid.count():
            item = self.info_grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        info_rows = [
            ("Project Name", name),
            ("Framework", framework),
            ("Interface", interface),
            ("Process Manager", manager),
            ("Uvicorn Workers", str(workers)),
            ("Nginx Workers", str(nginx_workers)),
            ("Domain", domain),
            ("Build Directory", data.get("build_dir", "—")),
            ("Source Path", data.get("config_path", "—")),
            ("Last Deploy", data.get("updated_at", "—")),
        ]

        for i, (key, val) in enumerate(info_rows):
            k = QLabel(key)
            k.setStyleSheet("color: #8b949e; font-size: 12px;")
            v = QLabel(str(val))
            v.setStyleSheet("color: #e6edf3; font-size: 12px;")
            v.setWordWrap(True)
            v.setOpenExternalLinks(True)
            self.info_grid.addWidget(k, i, 0)
            self.info_grid.addWidget(v, i, 1)

        # Config summary
        upstream_str = ", ".join(upstreams) if upstreams else f"{host}:{port}"
        summary = f"Upstreams: {upstream_str}\nWorkers: {workers} × {manager}"
        self.config_summary.setText(summary)
