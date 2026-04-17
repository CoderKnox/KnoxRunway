"""
Project Shell — Container holding all tool screens for a single project.
Includes Overview as the default landing screen.
"""

from PyQt6.QtWidgets import QWidget, QVBoxLayout, QStackedWidget

from ui.screens.overview import OverviewScreen
from tools.builder.screen import BuilderScreen
from tools.environment.screen import EnvironmentScreen
from tools.server.screen import ServerScreen
from tools.nginx.screen import NginxScreen
from tools.lifecycle.screen import LifecycleScreen
from ui.screens.config_editor import ConfigScreen


class ProjectShell(QWidget):
    def __init__(self, project_data):
        super().__init__()
        self.project_data = project_data

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.stack = QStackedWidget()
        layout.addWidget(self.stack)

        self.overview = OverviewScreen()
        self.builder = BuilderScreen()
        self.environment = EnvironmentScreen()
        self.server = ServerScreen()
        self.nginx = NginxScreen()
        self.lifecycle = LifecycleScreen()
        self.config_editor = ConfigScreen()

        self.screen_map = {
            "Overview": self.overview,
            "Builder": self.builder,
            "Environment": self.environment,
            "Server": self.server,
            "Nginx": self.nginx,
            "Lifecycle": self.lifecycle,
            "Config": self.config_editor,
        }

        for screen in self.screen_map.values():
            self.stack.addWidget(screen)

        self._load_all()

    def _load_all(self):
        for screen in self.screen_map.values():
            if hasattr(screen, "load_project"):
                screen.load_project(self.project_data)

    def navigate(self, tool_name):
        if tool_name in self.screen_map:
            self.stack.setCurrentWidget(self.screen_map[tool_name])

    def refresh_data(self, project_data):
        self.project_data = project_data
        self._load_all()

    def stop_all_services(self):
        self.server.stop_all()
        if hasattr(self.nginx, "stop"):
            self.nginx.stop()
