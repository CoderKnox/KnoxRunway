"""
Environment Screen - Runtime environment and dependency management.
"""

import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

from PyQt6.QtCore import QThread, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.config import load_deploy_config
from core.runtime import get_runtime_profile, runtime_env_path


def _rm_readonly(func, path, _):
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except Exception:
        pass


class EnvSetupThread(QThread):
    log = pyqtSignal(str)
    done = pyqtSignal(bool)

    def __init__(self, build_dir: str, config_path: str, mode: str = "all"):
        super().__init__()
        self.build_dir = Path(build_dir)
        self.config_path = Path(config_path)
        self.mode = mode

    def run(self):
        import traceback

        try:
            from tools.environment.service import create_virtual_env, install_requirements

            config = load_deploy_config(self.config_path)
            if self.mode in ("all", "create"):
                self.log.emit("Creating runtime environment...\n")
                create_virtual_env(self.build_dir, config)
                self.log.emit("OK Runtime environment ready.\n\n")

            if self.mode in ("all", "install"):
                self.log.emit("Installing dependencies...\n")
                install_requirements(self.build_dir, config)
                self.log.emit("\nOK Dependencies installed.\n")

            self.done.emit(True)
        except Exception as exc:
            self.log.emit(f"\nERROR: {exc}\n{traceback.format_exc()}\n")
            self.done.emit(False)


class PipListThread(QThread):
    result = pyqtSignal(list)

    def __init__(self, python_path: Path, cwd: Path):
        super().__init__()
        self.python_path = python_path
        self.cwd = cwd

    def run(self):
        try:
            if not self.python_path.exists():
                self.result.emit([])
                return
            proc = subprocess.run(
                [str(self.python_path), "-m", "pip", "list", "--format=json"],
                cwd=str(self.cwd),
                capture_output=True,
                text=True,
                timeout=30,
            )
            if proc.returncode == 0:
                self.result.emit(json.loads(proc.stdout))
            else:
                self.result.emit([])
        except Exception:
            self.result.emit([])


class PipActionThread(QThread):
    log = pyqtSignal(str)
    done = pyqtSignal(bool)

    def __init__(self, python_path: Path, cwd: Path, action: str, package: str):
        super().__init__()
        self.python_path = python_path
        self.cwd = cwd
        self.action = action
        self.package = package

    def run(self):
        if not self.python_path.exists():
            self.log.emit("ERROR: Python runtime executable not found.\n")
            self.done.emit(False)
            return

        if self.action == "install":
            cmd = [str(self.python_path), "-m", "pip", "install", self.package]
        elif self.action == "uninstall":
            cmd = [str(self.python_path), "-m", "pip", "uninstall", "-y", self.package]
        else:
            self.done.emit(False)
            return

        self.log.emit(f"$ {' '.join(cmd)}\n")
        try:
            proc = subprocess.Popen(
                cmd,
                cwd=str(self.cwd),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                universal_newlines=True,
            )
            if proc.stdout:
                for line in proc.stdout:
                    self.log.emit(line)
            proc.wait()
            ok = proc.returncode == 0
            self.log.emit(f"\n{'OK Done' if ok else 'FAIL Failed'}.\n")
            self.done.emit(ok)
        except Exception as exc:
            self.log.emit(f"\nError: {exc}\n")
            self.done.emit(False)


class EnvironmentScreen(QWidget):
    def __init__(self):
        super().__init__()
        self.project_data = None
        self.runtime = "python"
        self.runtime_profile = get_runtime_profile("python")
        self.runtime_config = None
        self._setup_thread = None
        self._pip_thread = None
        self._action_thread = None
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(15)

        header = QLabel("Environment")
        header.setObjectName("Header")
        layout.addWidget(header)

        desc = QLabel(
            "Manage runtime artifacts and dependency installation for the selected project."
        )
        desc.setObjectName("SubHeader")
        desc.setWordWrap(True)
        layout.addWidget(desc)

        self.status_lbl = QLabel("No project loaded.")
        self.status_lbl.setObjectName("SubHeader")
        layout.addWidget(self.status_lbl)

        row = QHBoxLayout()
        row.addStretch()

        self.create_btn = QPushButton("Create")
        self.create_btn.setObjectName("PrimaryButton")
        self.create_btn.clicked.connect(self._create_env)
        row.addWidget(self.create_btn)

        self.install_req_btn = QPushButton("Install Dependencies")
        self.install_req_btn.setObjectName("InfoButton")
        self.install_req_btn.clicked.connect(self._install_reqs)
        row.addWidget(self.install_req_btn)

        self.reset_btn = QPushButton("Delete Runtime Env")
        self.reset_btn.setObjectName("DangerButton")
        self.reset_btn.clicked.connect(self._reset_env)
        row.addWidget(self.reset_btn)
        layout.addLayout(row)

        install_row = QHBoxLayout()
        self.pkg_name_input = QLineEdit()
        self.pkg_name_input.setPlaceholderText("Python package name")
        self.pkg_name_input.textChanged.connect(self._filter_packages)

        self.pkg_ver_input = QLineEdit()
        self.pkg_ver_input.setPlaceholderText("Version (optional)")
        self.pkg_ver_input.setFixedWidth(160)

        install_pkg_btn = QPushButton("+ Install Package")
        install_pkg_btn.setObjectName("InfoButton")
        install_pkg_btn.clicked.connect(self._install_package)

        install_row.addWidget(self.pkg_name_input)
        install_row.addWidget(self.pkg_ver_input)
        install_row.addWidget(install_pkg_btn)
        layout.addLayout(install_row)

        content = QHBoxLayout()
        content.setSpacing(15)

        left = QVBoxLayout()
        left.addWidget(QLabel("INSTALLED PYTHON PACKAGES"))
        self.loading_lbl = QLabel("Loading packages...")
        self.loading_lbl.setStyleSheet("color: #d29922; font-size: 12px;")
        self.loading_lbl.setVisible(False)
        left.addWidget(self.loading_lbl)

        self.pkg_table = QTableWidget()
        self.pkg_table.setColumnCount(3)
        self.pkg_table.setHorizontalHeaderLabels(["Name", "Version", "Action"])
        self.pkg_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.pkg_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        self.pkg_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.pkg_table.setColumnWidth(2, 100)
        self.pkg_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.pkg_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.pkg_table.verticalHeader().setVisible(False)
        self.pkg_table.verticalHeader().setDefaultSectionSize(36)
        self.pkg_table.setObjectName("Terminal")
        left.addWidget(self.pkg_table)
        content.addLayout(left, stretch=1)

        right = QVBoxLayout()
        term_label = QLabel("CONSOLE")
        term_label.setObjectName("SectionLabel")
        right.addWidget(term_label)
        self.terminal = QPlainTextEdit()
        self.terminal.setObjectName("Terminal")
        self.terminal.setReadOnly(True)
        right.addWidget(self.terminal)
        content.addLayout(right, stretch=1)

        layout.addLayout(content)

    def _python_in_build(self) -> Path:
        build_dir = Path(self.project_data.get("build_dir", ""))
        if sys.platform == "win32":
            return build_dir / ".venv" / "Scripts" / "python.exe"
        return build_dir / ".venv" / "bin" / "python"

    def _build_env_path(self) -> Path:
        return runtime_env_path(Path(self.project_data.get("build_dir", "")), self.runtime)

    def _project_env_path(self) -> Path:
        return runtime_env_path(Path(self.project_data.get("config_path", "")), self.runtime)

    def load_project(self, project_data):
        self.project_data = project_data
        self.runtime = "python"
        self.runtime_profile = get_runtime_profile("python")
        self.runtime_config = None
        try:
            self.runtime_config = load_deploy_config(Path(project_data.get("config_path", "")))
            self.runtime = self.runtime_config.runtime
            self.runtime_profile = get_runtime_profile(self.runtime)
        except Exception:
            pass
        self._update_ui_state()

    def _append_log(self, text: str):
        self.terminal.insertPlainText(text)
        sb = self.terminal.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _update_ui_state(self):
        if not self.project_data:
            return

        build_dir = self.project_data.get("build_dir", "?")
        env_exists = self._build_env_path().exists()
        env_name = self.runtime_profile.env_dir_name
        status = f"OK {env_name} exists" if env_exists else f"MISSING {env_name}"
        self.status_lbl.setText(
            f"Runtime: {self.runtime_profile.display_name}  |  Build: {build_dir}  |  {status}"
        )
        self.reset_btn.setText(f"Delete {env_name}")

        self.create_btn.setVisible(not env_exists)
        self.install_req_btn.setVisible(True)
        self.reset_btn.setVisible(True)

        python_mode = self.runtime == "python"
        self.pkg_name_input.setEnabled(python_mode and env_exists)
        self.pkg_ver_input.setEnabled(python_mode and env_exists)

        if python_mode and env_exists:
            self._load_packages()
        else:
            self.loading_lbl.setVisible(False)
            self.pkg_table.setRowCount(0)
            if not python_mode:
                self._append_log(
                    f"Package table disabled for {self.runtime_profile.display_name} runtime.\n"
                )

    def _load_packages(self):
        if self.runtime != "python":
            return
        self.loading_lbl.setVisible(True)
        self.pkg_table.setRowCount(0)
        self._pip_thread = PipListThread(self._python_in_build(), Path(self.project_data.get("build_dir", "")))
        self._pip_thread.result.connect(self._on_packages_loaded)
        self._pip_thread.start()

    def _on_packages_loaded(self, packages):
        self.loading_lbl.setVisible(False)
        self.pkg_table.setRowCount(0)
        for pkg in packages:
            row = self.pkg_table.rowCount()
            self.pkg_table.insertRow(row)

            name = pkg.get("name", "?")
            version = pkg.get("version", "?")
            name_item = QTableWidgetItem(name)
            ver_item = QTableWidgetItem(version)
            name_item.setForeground(Qt.GlobalColor.white)
            ver_item.setForeground(Qt.GlobalColor.gray)
            self.pkg_table.setItem(row, 0, name_item)
            self.pkg_table.setItem(row, 1, ver_item)

            rm_btn = QPushButton("Remove")
            rm_btn.setObjectName("DangerButton")
            rm_btn.setFixedHeight(28)
            rm_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            rm_btn.clicked.connect(lambda _, n=name: self._remove_package(n))
            self.pkg_table.setCellWidget(row, 2, rm_btn)

    def _filter_packages(self, text):
        query = text.lower().strip()
        for idx in range(self.pkg_table.rowCount()):
            item = self.pkg_table.item(idx, 0)
            if not item:
                continue
            self.pkg_table.setRowHidden(idx, query not in item.text().lower())

    def _install_package(self):
        if self.runtime != "python":
            self._append_log("Manual package install is currently Python-only.\n")
            return
        name = self.pkg_name_input.text().strip()
        if not name or not self.project_data:
            return
        version = self.pkg_ver_input.text().strip()
        pkg_spec = f"{name}=={version}" if version else name
        self.pkg_name_input.clear()
        self.pkg_ver_input.clear()
        self.terminal.clear()

        self._action_thread = PipActionThread(
            self._python_in_build(),
            Path(self.project_data.get("build_dir", "")),
            "install",
            pkg_spec,
        )
        self._action_thread.log.connect(self._append_log)
        self._action_thread.done.connect(lambda ok: self._load_packages() if ok else None)
        self._action_thread.start()

    def _remove_package(self, pkg_name):
        if self.runtime != "python":
            return
        self.terminal.clear()
        self._action_thread = PipActionThread(
            self._python_in_build(),
            Path(self.project_data.get("build_dir", "")),
            "uninstall",
            pkg_name,
        )
        self._action_thread.log.connect(self._append_log)
        self._action_thread.done.connect(lambda ok: self._load_packages() if ok else None)
        self._action_thread.start()

    def _create_env(self):
        self._run_setup("create")

    def _install_reqs(self):
        self._run_setup("install")

    def _run_setup(self, mode):
        if not self.project_data:
            return
        build_dir = self.project_data.get("build_dir")
        if not build_dir:
            self._append_log("ERROR: Build directory is not set for this project.\n")
            return
        self.terminal.clear()
        self.create_btn.setEnabled(False)
        self.install_req_btn.setEnabled(False)
        self.reset_btn.setEnabled(False)

        self._setup_thread = EnvSetupThread(
            build_dir,
            self.project_data.get("config_path"),
            mode=mode,
        )
        self._setup_thread.log.connect(self._append_log)
        self._setup_thread.done.connect(self._on_setup_done)
        self._setup_thread.start()

    def _on_setup_done(self, success):
        self.create_btn.setEnabled(True)
        self.install_req_btn.setEnabled(True)
        self.reset_btn.setEnabled(True)
        self._append_log(f"\n{'OK Operation complete.' if success else 'FAIL Operation failed.'}\n")
        self._update_ui_state()

    def _reset_env(self):
        if not self.project_data:
            return

        env_name = self.runtime_profile.env_dir_name
        reply = QMessageBox.question(
            self,
            "Delete Runtime Environment",
            f"Delete {env_name} from the source project folder?\n\n"
            "This removes local runtime artifacts for the hosted project.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self.terminal.clear()
        project_env = self._project_env_path()
        build_env = self._build_env_path()
        removed_any = False

        for label, target in (("project", project_env), ("build", build_env)):
            if not target.exists():
                continue
            try:
                self._append_log(f"Removing {env_name} from {label} path: {target}\n")
                if target.is_dir():
                    shutil.rmtree(target, onerror=_rm_readonly)
                else:
                    target.unlink(missing_ok=True)
                removed_any = True
            except Exception as exc:
                self._append_log(f"ERROR removing {target}: {exc}\n")

        if removed_any:
            self._append_log("OK Runtime environment removed.\n")
        else:
            self._append_log(f"No {env_name} folder found to delete.\n")
        self._update_ui_state()
