"""
Knox Infrastructure Suite — Main UI Application.
Sidebar navigation + deploy dialog + project shells.
"""

import sys
import os
import shutil
import stat
from pathlib import Path

# Ensure root is on path for core/ and tools/ imports
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget,
                             QHBoxLayout, QStackedWidget, QFileDialog, QMessageBox)
from PyQt6.QtCore import Qt

from ui.sidebar import Sidebar
from ui.screens.dashboard import DashboardScreen
from ui.screens.project_shell import ProjectShell
from ui.dialogs.deploy_dialog import DeployDialog
from core.state import state_manager


class KnoxApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Knox Infrastructure Suite")
        self.resize(1200, 800)

        central = QWidget()
        central.setObjectName("MainFrame")
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.sidebar = Sidebar()
        main_layout.addWidget(self.sidebar)

        self.stack = QStackedWidget()
        main_layout.addWidget(self.stack)

        # Dashboard Screen
        self.dashboard = DashboardScreen()
        self.stack.addWidget(self.dashboard)

        # Project Shells map project_name -> ProjectShell
        self.project_shells = {}

        self.setCentralWidget(central)
        self._connect_signals()
        self._load_styles()

        self.reload_sidebar_projects()

    def _load_styles(self):
        style_path = os.path.join(os.path.dirname(__file__), "styles.qss")
        if os.path.exists(style_path):
            with open(style_path, "r", encoding="utf-8") as f:
                self.setStyleSheet(f.read())

    def _connect_signals(self):
        self.sidebar.navigate_dashboard.connect(self._nav_dashboard)
        self.sidebar.navigate_project_tool.connect(self._nav_project_tool)

        self.dashboard.project_selected.connect(self._on_dashboard_project_selected)
        self.dashboard.project_delete_requested.connect(self._on_dashboard_project_delete)
        self.dashboard.add_project_requested.connect(self._add_project)

    def reload_sidebar_projects(self):
        projects = state_manager.get_projects()
        project_names = {p.get("name") for p in projects if p.get("name")}

        # Remove stale shells
        for name in list(self.project_shells.keys()):
            if name not in project_names:
                shell = self.project_shells.pop(name)
                shell.stop_all_services()
                self.stack.removeWidget(shell)
                shell.deleteLater()

        # Rebuild sidebar list from current state
        self.sidebar.clear_projects()
        for proj in projects:
            name = proj.get("name")
            if name:
                self.sidebar.add_project(name)
                if name not in self.project_shells:
                    shell = ProjectShell(proj)
                    # Connect overview quick actions
                    shell.overview.quick_action.connect(
                        lambda action, s=shell: self._handle_quick_action(s, action)
                    )
                    self.stack.addWidget(shell)
                    self.project_shells[name] = shell
                else:
                    self.project_shells[name].refresh_data(proj)

    def _nav_dashboard(self):
        self.dashboard.reload_projects()
        self.stack.setCurrentWidget(self.dashboard)

    def _nav_project_tool(self, project_name, tool_name):
        if project_name in self.project_shells:
            shell = self.project_shells[project_name]
            shell.navigate(tool_name)
            self.stack.setCurrentWidget(shell)

    def _on_dashboard_project_selected(self, project_data):
        name = project_data.get("name")
        self.sidebar.set_active(name, "Overview")
        self._nav_project_tool(name, "Overview")

    def _on_dashboard_project_delete(self, project_data):
        self._delete_project(project_data)

    def _add_project(self):
        dir_path = QFileDialog.getExistingDirectory(
            self, "Select Project Root (containing .server/config.yaml)"
        )
        if not dir_path:
            return

        # ── Launch Deploy Dialog (full pipeline popup) ──
        dialog = DeployDialog(dir_path, parent=self)
        dialog.deploy_success.connect(self._on_deploy_success)
        dialog.exec()

    def _on_deploy_success(self, project_name, config_path, build_dir, auto_start=False):
        """Called when the deploy dialog finishes successfully."""
        state_manager.save_project(project_name, config_path, build_dir)
        state_manager.update_tool_status(project_name, "builder", "done")
        state_manager.update_tool_status(project_name, "environment", "done")

        self.dashboard.reload_projects()
        self.reload_sidebar_projects()

        if auto_start:
            shell = self.project_shells.get(project_name)
            if shell:
                self.sidebar.set_active(project_name, "Server")
                self._handle_quick_action(shell, "start_servers")
            else:
                self.sidebar.set_active(project_name, "Overview")
                self._nav_project_tool(project_name, "Overview")
        else:
            self.sidebar.set_active(project_name, "Overview")
            self._nav_project_tool(project_name, "Overview")

    def _handle_quick_action(self, shell, action):
        """Handle quick actions from the Overview screen."""
        if action == "start_servers":
            shell.navigate("Server")
            self.stack.setCurrentWidget(shell)
            shell.server.start_all()
        elif action == "run_lifecycle":
            shell.navigate("Lifecycle")
            self.stack.setCurrentWidget(shell)
            shell.lifecycle._run_all_quick()
        elif action == "rebuild":
            shell.navigate("Builder")
            self.stack.setCurrentWidget(shell)
            shell.builder.start_build()
        elif action == "reset_env":
            shell.navigate("Environment")
            self.stack.setCurrentWidget(shell)
            shell.environment._reset_env()

    @staticmethod
    def _rmtree_readonly(path: Path):
        def _rm_readonly(func, target, _):
            try:
                os.chmod(target, stat.S_IWRITE)
                func(target)
            except Exception:
                pass

        shutil.rmtree(path, onerror=_rm_readonly)

    def _delete_project(self, project_data):
        name = project_data.get("name", "")
        if not name:
            return

        answer = QMessageBox.question(
            self,
            "Delete Hosted Project",
            f"Delete hosted project '{name}'?\n\n"
            "This removes it from Knox and deletes its build directory.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        shell = self.project_shells.pop(name, None)
        if shell:
            shell.stop_all_services()
            self.stack.removeWidget(shell)
            shell.deleteLater()

        self.sidebar.remove_project(name)
        state_manager.delete_project(name)

        build_dir = Path(project_data.get("build_dir", ""))
        builds_root = Path(ROOT_DIR) / ".builds"
        try:
            if build_dir.exists() and build_dir.resolve().is_relative_to(builds_root.resolve()):
                self._rmtree_readonly(build_dir)
        except Exception:
            pass

        self._nav_dashboard()
        self.reload_sidebar_projects()

    def closeEvent(self, event):
        for shell in self.project_shells.values():
            shell.stop_all_services()
        event.accept()


def main():
    app = QApplication(sys.argv)
    window = KnoxApp()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
