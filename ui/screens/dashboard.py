"""
Dashboard Screen - Home screen showing hosted projects.
"""

from datetime import datetime
from pathlib import Path

import yaml
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.state import state_manager


def _time_ago(iso_str):
    if not iso_str or iso_str == "-":
        return "-"
    try:
        dt = datetime.fromisoformat(iso_str)
        delta = datetime.now() - dt
        secs = int(delta.total_seconds())
        if secs < 60:
            return "just now"
        if secs < 3600:
            return f"{secs // 60} min ago"
        if secs < 86400:
            h = secs // 3600
            return f"{h} hour{'s' if h > 1 else ''} ago"
        d = secs // 86400
        return f"{d} day{'s' if d > 1 else ''} ago"
    except Exception:
        return "-"


class DashboardScreen(QWidget):
    project_selected = pyqtSignal(dict)
    project_delete_requested = pyqtSignal(dict)
    add_project_requested = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.init_ui()

    def init_ui(self):
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(30, 30, 30, 30)
        self.main_layout.setSpacing(20)

        head = QHBoxLayout()
        header = QLabel("Hosted Projects")
        header.setObjectName("Header")
        add_btn = QPushButton("+ Add Project")
        add_btn.setObjectName("PrimaryButton")
        add_btn.clicked.connect(self.add_project_requested.emit)
        head.addWidget(header)
        head.addStretch()
        head.addWidget(add_btn)
        self.main_layout.addLayout(head)

        sub = QLabel("Select a project to manage tools, or delete hosted entries.")
        sub.setObjectName("SubHeader")
        self.main_layout.addWidget(sub)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        self.grid_widget = QWidget()
        self.grid_widget.setStyleSheet("background: transparent;")
        self.grid_layout = QGridLayout(self.grid_widget)
        self.grid_layout.setSpacing(20)
        self.grid_layout.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        scroll.setWidget(self.grid_widget)
        self.main_layout.addWidget(scroll)

        self.reload_projects()

    def reload_projects(self):
        for i in reversed(range(self.grid_layout.count())):
            w = self.grid_layout.itemAt(i).widget()
            if w:
                w.setParent(None)

        projects = state_manager.get_projects()
        row, col = 0, 0
        for proj in projects:
            card = self._make_project_card(proj)
            self.grid_layout.addWidget(card, row, col)
            col += 1
            if col > 2:
                col = 0
                row += 1

        self.grid_layout.addWidget(self._make_add_card(), row, col)

    def _live_url_for_project(self, proj: dict) -> str:
        config_path = Path(proj.get("config_path", "")) / ".server" / "config.yaml"
        if not config_path.exists():
            return "-"
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                raw = yaml.safe_load(f) or {}
            runtime = raw.get("RUNTIME", {})
            host = runtime.get("host", "127.0.0.1")
            port = runtime.get("port", 8000)
            return f"http://{host}:{port}"
        except Exception:
            return "-"

    def _make_project_card(self, proj):
        card = QFrame()
        card.setObjectName("ProjectCard")
        card.setFixedSize(320, 190)
        card.setAttribute(Qt.WidgetAttribute.WA_Hover)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(6)

        title_row = QHBoxLayout()
        name = QLabel(proj.get("name", "Unknown"))
        name.setObjectName("CardTitle")
        server_st = (proj.get("tool_status", {}) or {}).get("server", "stopped")
        dot = QLabel("●")
        dot.setStyleSheet(
            "color: #3fb950; font-size: 14px;"
            if server_st == "running"
            else "color: #f85149; font-size: 14px;"
        )
        title_row.addWidget(name)
        title_row.addStretch()
        title_row.addWidget(dot)
        layout.addLayout(title_row)

        ports = proj.get("worker_ports", [])
        ports_lbl = QLabel(f"Ports: {', '.join(str(p) for p in ports) if ports else '-'}")
        ports_lbl.setStyleSheet("color: #d2a8ff; font-size: 11px;")
        layout.addWidget(ports_lbl)

        url = self._live_url_for_project(proj)
        url_lbl = QLabel()
        if url != "-":
            url_lbl.setText(
                f'Live URL: <a href="{url}" style="color: #58a6ff; text-decoration: none;">{url}</a>'
            )
        else:
            url_lbl.setText("Live URL: -")
        url_lbl.setOpenExternalLinks(True)
        url_lbl.setStyleSheet("color: #8b949e; font-size: 11px;")
        layout.addWidget(url_lbl)

        deploy_lbl = QLabel(f"Last deploy: {_time_ago(proj.get('updated_at'))}")
        deploy_lbl.setObjectName("CardSubtitle")
        layout.addWidget(deploy_lbl)
        layout.addStretch()

        btn_row = QHBoxLayout()
        manage_btn = QPushButton("Manage ->")
        manage_btn.clicked.connect(lambda _, p=proj: self.project_selected.emit(p))
        delete_btn = QPushButton("Delete")
        delete_btn.setObjectName("DangerButton")
        delete_btn.clicked.connect(lambda _, p=proj: self.project_delete_requested.emit(p))
        btn_row.addWidget(manage_btn)
        btn_row.addWidget(delete_btn)
        layout.addLayout(btn_row)
        return card

    def _make_add_card(self):
        card = QFrame()
        card.setObjectName("AddCard")
        card.setFixedSize(320, 190)
        card.setAttribute(Qt.WidgetAttribute.WA_Hover)

        layout = QVBoxLayout(card)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon = QLabel("+")
        icon.setObjectName("CardIcon")
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        text = QLabel("Add New Project")
        text.setObjectName("CardTitle")
        text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        btn = QPushButton("Select Folder")
        btn.setObjectName("PrimaryButton")
        btn.clicked.connect(self.add_project_requested.emit)
        layout.addWidget(icon)
        layout.addWidget(text)
        layout.addWidget(btn)
        return card

