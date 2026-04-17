"""
Deploy Dialog — Full pipeline popup with step progress, live terminal,
config panel, auto-start option, failure handling and retry.
"""

import traceback
from pathlib import Path

from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                             QPushButton, QPlainTextEdit, QFrame, QCheckBox,
                             QProgressBar, QWidget, QSizePolicy)
from PyQt6.QtCore import pyqtSignal, QThread, Qt
from PyQt6.QtGui import QFont


# ─── Pipeline Thread ──────────────────────────────────────────────────────────

class PipelineThread(QThread):
    log = pyqtSignal(str)
    step_update = pyqtSignal(int, str)   # step_index, status ("running"|"done"|"failed")
    finished = pyqtSignal(bool, str)     # success, build_dir

    STEPS = [
        "Building Project",
        "Creating Virtual Environment",
        "Installing Dependencies",
        "Running Migrations",
        "Starting Server",
    ]

    def __init__(self, project_path, auto_start=True):
        super().__init__()
        self.project_path = Path(project_path)
        self.auto_start = auto_start
        self.server_process = None

    def run(self):
        current_step = None
        try:
            # ── Step 0: Build ──
            current_step = 0
            self.step_update.emit(0, "running")
            self.log.emit("━━━ Step 1/5: Building Project ━━━\n")

            from core.config import load_deploy_config
            self.log.emit(f"Loading .server/config.yaml from {self.project_path}...\n")
            c = load_deploy_config(self.project_path)
            self.log.emit(f"Project: {c.project_name}\n")
            self.log.emit(f"Framework: {c.framework} | Interface: {c.interface}\n\n")

            from tools.builder.service import prepare_build_dir, copy_project_files
            self.log.emit("Preparing build directory...\n")
            build_dir = prepare_build_dir(c.project_name, force_rebuild=True)
            self.log.emit(f"Build dir: {build_dir}\n")

            self.log.emit("Copying project files...\n")
            count = copy_project_files(self.project_path, build_dir, c)
            self.log.emit(f"Copied {count} files.\n\n")
            self.step_update.emit(0, "done")

            # ── Step 1: Venv ──
            current_step = 1
            self.step_update.emit(1, "running")
            self.log.emit("━━━ Step 2/5: Creating Virtual Environment ━━━\n")

            from tools.environment.service import create_virtual_env
            create_virtual_env(build_dir, c)
            self.log.emit("Virtual environment ready.\n\n")
            self.step_update.emit(1, "done")

            # ── Step 2: Install ──
            current_step = 2
            self.step_update.emit(2, "running")
            self.log.emit("━━━ Step 3/5: Installing Dependencies ━━━\n")

            from tools.environment.service import install_requirements
            install_requirements(build_dir, c)
            self.log.emit("All dependencies installed.\n\n")
            self.step_update.emit(2, "done")

            # ── Step 3: Lifecycle ──
            current_step = 3
            self.step_update.emit(3, "running")
            self.log.emit("━━━ Step 4/5: Running Lifecycle Commands ━━━\n")

            from tools.environment.service import build_runtime_env
            from tools.lifecycle.service import run_lifecycle_commands

            env = build_runtime_env(c, build_dir)
            run_lifecycle_commands(build_dir, c, env)
            self.log.emit("Lifecycle commands complete.\n\n")
            self.step_update.emit(3, "done")

            # ── Step 4: Start Server (optional) ──
            current_step = 4
            self.step_update.emit(4, "running")
            if self.auto_start:
                self.log.emit("━━━ Step 5/5: Starting Server ━━━\n")
                self.log.emit("Auto-start requested. Processes will be managed by Knox Server Manager.\n")
                import time
                time.sleep(1)
                self.step_update.emit(4, "done")
            else:
                self.step_update.emit(4, "done")
                self.log.emit("━━━ Step 5/5: Skipped (Auto-start OFF) ━━━\n")

            self.log.emit("\n🎉 Deployment Complete!\n")
            self.finished.emit(True, str(build_dir))

        except Exception as e:
            self.log.emit(f"\n❌ ERROR: {e}\n{traceback.format_exc()}\n")
            if current_step is not None:
                self.step_update.emit(current_step, "failed")
            self.finished.emit(False, "")


# ─── Step Indicator Widget ────────────────────────────────────────────────────

class StepIndicator(QWidget):
    ICONS = {"pending": "○", "running": "◎", "done": "✔", "failed": "✘"}
    COLORS = {
        "pending": "#484f58",
        "running": "#d29922",
        "done": "#3fb950",
        "failed": "#f85149",
    }

    def __init__(self, label):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 4)
        layout.setSpacing(10)

        self.icon_lbl = QLabel(self.ICONS["pending"])
        self.icon_lbl.setFixedWidth(20)
        self.icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.text_lbl = QLabel(label)

        layout.addWidget(self.icon_lbl)
        layout.addWidget(self.text_lbl)
        layout.addStretch()

        self.set_status("pending")

    def set_status(self, status):
        icon = self.ICONS.get(status, "○")
        color = self.COLORS.get(status, "#484f58")
        self.icon_lbl.setText(icon)
        self.icon_lbl.setStyleSheet(f"color: {color}; font-size: 16px; font-weight: bold;")
        weight = "bold" if status == "running" else "normal"
        self.text_lbl.setStyleSheet(f"color: {color}; font-size: 13px; font-weight: {weight};")


# ─── Deploy Dialog ────────────────────────────────────────────────────────────

class DeployDialog(QDialog):
    deploy_success = pyqtSignal(str, str, str, bool)  # project_name, config_path, build_dir, auto_start

    def __init__(self, project_path, parent=None):
        super().__init__(parent)
        self.project_path = project_path
        self.setWindowTitle("🚀 Deploying Project")
        self.resize(900, 600)
        self.setModal(True)
        self.setStyleSheet("""
            QDialog { background-color: #0d1117; color: #e6edf3; }
        """)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # ── Header ──
        header_frame = QFrame()
        header_frame.setStyleSheet("background-color: #161b22; padding: 15px; border-bottom: 1px solid #30363d;")
        header_layout = QHBoxLayout(header_frame)
        title = QLabel("🚀  Deploying Project")
        title.setStyleSheet("font-size: 18px; font-weight: bold; color: #ffffff; padding: 5px;")
        header_layout.addWidget(title)
        header_layout.addStretch()
        main_layout.addWidget(header_frame)

        # ── Content: Left (terminal) + Right (steps + config) ──
        content = QHBoxLayout()
        content.setContentsMargins(15, 15, 15, 15)
        content.setSpacing(15)

        # Left: Terminal
        self.terminal = QPlainTextEdit()
        self.terminal.setReadOnly(True)
        self.terminal.setStyleSheet("""
            QPlainTextEdit {
                font-family: 'Consolas', monospace; font-size: 12px;
                background-color: #010409; color: #a5d6ff;
                border: 1px solid #21262d; border-radius: 8px; padding: 10px;
            }
        """)
        content.addWidget(self.terminal, stretch=3)

        # Right: Steps + Config
        right_panel = QVBoxLayout()
        right_panel.setSpacing(10)

        # Steps
        steps_label = QLabel("PIPELINE PROGRESS")
        steps_label.setStyleSheet("font-size: 11px; font-weight: 600; color: #484f58; letter-spacing: 1px;")
        right_panel.addWidget(steps_label)

        self.step_indicators = []
        for name in PipelineThread.STEPS:
            indicator = StepIndicator(name)
            self.step_indicators.append(indicator)
            right_panel.addWidget(indicator)

        # Separator
        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet("background-color: #21262d;")
        right_panel.addWidget(sep)

        # Config info
        config_label = QLabel("PROJECT CONFIG")
        config_label.setStyleSheet("font-size: 11px; font-weight: 600; color: #484f58; letter-spacing: 1px;")
        right_panel.addWidget(config_label)

        self.config_panel = QLabel("Loading...")
        self.config_panel.setStyleSheet("color: #8b949e; font-size: 12px;")
        self.config_panel.setWordWrap(True)
        right_panel.addWidget(self.config_panel)

        # Load config info immediately
        self._load_config_info()

        right_panel.addStretch()

        # Auto-start checkbox
        self.auto_start_cb = QCheckBox("Auto start server after setup")
        self.auto_start_cb.setChecked(True)
        self.auto_start_cb.setStyleSheet("color: #8b949e; font-size: 12px;")
        right_panel.addWidget(self.auto_start_cb)

        right_widget = QWidget()
        right_widget.setLayout(right_panel)
        right_widget.setFixedWidth(260)
        content.addWidget(right_widget)

        main_layout.addLayout(content)

        # ── Footer ──
        footer = QHBoxLayout()
        footer.setContentsMargins(15, 10, 15, 15)

        self.status_lbl = QLabel("⏳ Preparing...")
        self.status_lbl.setStyleSheet("color: #d29922; font-size: 13px; font-weight: 600;")
        footer.addWidget(self.status_lbl)
        footer.addStretch()

        self.retry_btn = QPushButton("Retry")
        self.retry_btn.setStyleSheet("""
            QPushButton { background-color: #21262d; color: #f0883e; border: 1px solid #30363d;
                          border-radius: 6px; padding: 8px 16px; font-weight: 500; }
            QPushButton:hover { background-color: #30363d; }
        """)
        self.retry_btn.setVisible(False)
        self.retry_btn.clicked.connect(self._retry)
        footer.addWidget(self.retry_btn)

        self.close_btn = QPushButton("Close")
        self.close_btn.setStyleSheet("""
            QPushButton { background-color: #21262d; color: #c9d1d9; border: 1px solid #30363d;
                          border-radius: 6px; padding: 8px 16px; font-weight: 500; }
            QPushButton:hover { background-color: #30363d; }
        """)
        self.close_btn.setEnabled(False)
        self.close_btn.clicked.connect(self.accept)
        footer.addWidget(self.close_btn)

        main_layout.addLayout(footer)

        # Start pipeline
        self._start_pipeline()

    def _load_config_info(self):
        try:
            from core.config import load_deploy_config
            c = load_deploy_config(Path(self.project_path))
            info = (
                f"Name: {c.project_name}\n"
                f"Framework: {c.framework}\n"
                f"Interface: {c.interface}\n"
                f"Manager: {c.manager}\n"
                f"Workers: {c.worker_count}\n"
                f"Port: {c.port}\n"
                f"Domain: {c.domain or '—'}"
            )
            self.config_panel.setText(info)
        except Exception as e:
            self.config_panel.setText(f"Error loading config:\n{e}")

    def _start_pipeline(self):
        self.terminal.clear()
        self.retry_btn.setVisible(False)
        self.close_btn.setEnabled(False)
        self.status_lbl.setText("⏳ Deploying...")
        self.status_lbl.setStyleSheet("color: #d29922; font-size: 13px; font-weight: 600;")

        for ind in self.step_indicators:
            ind.set_status("pending")

        self._thread = PipelineThread(
            self.project_path,
            auto_start=self.auto_start_cb.isChecked(),
        )
        self._thread.log.connect(self._on_log)
        self._thread.step_update.connect(self._on_step)
        self._thread.finished.connect(self._on_finished)
        self._thread.start()

    def _on_log(self, text):
        self.terminal.insertPlainText(text)
        sb = self.terminal.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _on_step(self, idx, status):
        if 0 <= idx < len(self.step_indicators):
            self.step_indicators[idx].set_status(status)

    def _on_finished(self, success, build_dir):
        self.close_btn.setEnabled(True)
        if success:
            self.status_lbl.setText("✅ Project is Live!")
            self.status_lbl.setStyleSheet("color: #3fb950; font-size: 13px; font-weight: 600;")

            # Emit success signal
            try:
                from core.config import load_deploy_config
                c = load_deploy_config(Path(self.project_path))
                self.deploy_success.emit(c.project_name, str(self.project_path), build_dir, self.auto_start_cb.isChecked())
            except:
                self.deploy_success.emit("Unknown", str(self.project_path), build_dir, self.auto_start_cb.isChecked())
        else:
            self.status_lbl.setText("❌ Deployment Failed")
            self.status_lbl.setStyleSheet("color: #f85149; font-size: 13px; font-weight: 600;")
            self.retry_btn.setVisible(True)
            # Mark any still-running steps as failed
            for ind in self.step_indicators:
                pass  # already handled by step_update

    def _retry(self):
        self._start_pipeline()
