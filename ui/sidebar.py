"""
Sidebar — Persistent left navigation panel with project trees.
"""

from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QLabel, QPushButton, 
                             QScrollArea, QFrame)
from PyQt6.QtCore import pyqtSignal, Qt

TOOLS = [
    ("📊", "Overview"),
    ("📦", "Builder"),
    ("🐍", "Environment"),
    ("🚀", "Server"),
    ("🌐", "Nginx"),
    ("⚙️", "Lifecycle"),
    ("📝", "Config"),
]

class ProjectMenu(QWidget):
    navigate = pyqtSignal(str, str) # project_name, tool_name

    def __init__(self, project_name):
        super().__init__()
        self.project_name = project_name
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(0)

        self.btn_header = QPushButton(f"📁  {project_name}")
        self.btn_header.setObjectName("SidebarProjectHeader")
        self.btn_header.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_header.clicked.connect(self.toggle)
        self.layout.addWidget(self.btn_header)

        self.tools_container = QWidget()
        self.tools_layout = QVBoxLayout(self.tools_container)
        self.tools_layout.setContentsMargins(15, 0, 0, 0)
        self.tools_layout.setSpacing(0)

        self.tool_buttons = {}
        for icon, name in TOOLS:
            btn = QPushButton(f"  {icon}  {name}")
            btn.setObjectName("SidebarButton")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _, n=name: self._tool_clicked(n))
            self.tools_layout.addWidget(btn)
            self.tool_buttons[name] = btn

        self.layout.addWidget(self.tools_container)
        self.tools_container.setVisible(False)
        self.is_expanded = False

    def toggle(self):
        self.is_expanded = not self.is_expanded
        self.tools_container.setVisible(self.is_expanded)
        self.btn_header.setText(f"📂  {self.project_name}" if self.is_expanded else f"📁  {self.project_name}")

    def expand(self):
        if not self.is_expanded:
            self.is_expanded = True
            self.tools_container.setVisible(True)
            self.btn_header.setText(f"📂  {self.project_name}")

    def _tool_clicked(self, tool_name):
        self.navigate.emit(self.project_name, tool_name)
        
    def clear_active(self):
        self.btn_header.setObjectName("SidebarProjectHeader")
        self.btn_header.style().unpolish(self.btn_header)
        self.btn_header.style().polish(self.btn_header)
        for btn in self.tool_buttons.values():
            btn.setObjectName("SidebarButton")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def set_active(self, tool_name):
        self.clear_active()
        self.btn_header.setObjectName("SidebarProjectHeaderActive")
        self.btn_header.style().unpolish(self.btn_header)
        self.btn_header.style().polish(self.btn_header)
        
        if tool_name in self.tool_buttons:
            btn = self.tool_buttons[tool_name]
            btn.setObjectName("SidebarButtonActive")
            btn.style().unpolish(btn)
            btn.style().polish(btn)


class Sidebar(QWidget):
    navigate_dashboard = pyqtSignal()
    navigate_project_tool = pyqtSignal(str, str) # project_name, tool_name

    def __init__(self):
        super().__init__()
        self.setObjectName("Sidebar")
        self.setFixedWidth(220)
        self.project_menus = {}
        self.init_ui()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Logo
        logo = QLabel("Knox Suite")
        logo.setObjectName("SidebarLogo")
        main_layout.addWidget(logo)

        # Dashboard Button
        self.btn_dashboard = QPushButton("  📊  Dashboard")
        self.btn_dashboard.setObjectName("SidebarButtonActive")
        self.btn_dashboard.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_dashboard.clicked.connect(self._on_dashboard_click)
        main_layout.addWidget(self.btn_dashboard)

        sep = QLabel()
        sep.setFixedHeight(1)
        sep.setStyleSheet("background-color: #21262d; margin: 10px 0;")
        main_layout.addWidget(sep)

        # Scroll Area for Projects
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        
        scroll_content = QWidget()
        scroll_content.setStyleSheet("background: transparent;")
        self.projects_layout = QVBoxLayout(scroll_content)
        self.projects_layout.setContentsMargins(0, 0, 0, 0)
        self.projects_layout.setSpacing(0)
        self.projects_layout.addStretch() # will insert before this stretch

        scroll.setWidget(scroll_content)
        main_layout.addWidget(scroll)

        # Version at bottom
        version = QLabel("  v2.0.1")
        version.setObjectName("SidebarProjectName")
        version.setContentsMargins(15, 10, 15, 10)
        main_layout.addWidget(version)

    def _on_dashboard_click(self):
        self.set_active("Dashboard", None)
        self.navigate_dashboard.emit()

    def add_project(self, project_name):
        if project_name in self.project_menus:
            return
        menu = ProjectMenu(project_name)
        menu.navigate.connect(self._on_project_tool_click)
        self.project_menus[project_name] = menu
        # Insert before stretch
        self.projects_layout.insertWidget(self.projects_layout.count() - 1, menu)

    def _on_project_tool_click(self, project_name, tool_name):
        self.set_active(project_name, tool_name)
        self.navigate_project_tool.emit(project_name, tool_name)

    def set_active(self, active_project, active_tool):
        # Update Dashboard btn
        if active_project == "Dashboard":
            self.btn_dashboard.setObjectName("SidebarButtonActive")
        else:
            self.btn_dashboard.setObjectName("SidebarButton")
        self.btn_dashboard.style().unpolish(self.btn_dashboard)
        self.btn_dashboard.style().polish(self.btn_dashboard)

        # Update Project Menus
        for name, menu in self.project_menus.items():
            if name == active_project:
                menu.expand()
                menu.set_active(active_tool)
            else:
                menu.clear_active()

    def clear_projects(self):
        for name, menu in list(self.project_menus.items()):
            menu.setParent(None)
            menu.deleteLater()
        self.project_menus.clear()

    def remove_project(self, project_name):
        menu = self.project_menus.pop(project_name, None)
        if menu:
            menu.setParent(None)
            menu.deleteLater()
