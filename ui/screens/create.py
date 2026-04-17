from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
                             QPushButton, QFileDialog, QPlainTextEdit, QFrame)
from PyQt6.QtCore import Qt, pyqtSignal, QThread
from core.state import state_manager
import subprocess
import os

class DeployThread(QThread):
    log_signal = pyqtSignal(str)
    finished_signal = pyqtSignal(bool, str) # success, build_dir

    def __init__(self, project_path):
        super().__init__()
        self.project_path = project_path

    def run(self):
        from core.config import load_deploy_config
        from tools.builder.service import copy_project_files, prepare_build_dir
        from tools.environment.service import (
            build_runtime_env,
            create_virtual_env,
            install_requirements,
        )
        from tools.lifecycle.service import run_lifecycle_commands
        from tools.nginx.service import generate_nginx_config
        from pathlib import Path
        import traceback

        proj_path = Path(self.project_path)
        
        try:
            self.log_signal.emit(f"Loading .server/config.yaml from {proj_path}...\n")
            c = load_deploy_config(proj_path)
            self.log_signal.emit(f"Config loaded for {c.project_name}\n")
            
            self.log_signal.emit("Copying files to build directory...\n")
            build_dir = prepare_build_dir(c.project_name, force_rebuild=True)
            copy_project_files(proj_path, build_dir, c)
            self.log_signal.emit("Files copied successfully.\n")

            self.log_signal.emit("Setting up Virtual Environment...\n")
            create_virtual_env(build_dir, c)
            self.log_signal.emit("Installing requirements...\n")
            
            # Since environment commands use subprocess printing to stdout we will monkey patch or just call
            # To actually capture stdout we can use subprocess redirect. Since the tool uses `_run`, 
            # we will just trust it or run main.py as a subprocess, but for a true UI we should call the funcs
            # and accept that logs might output to real console, while we print high level status here.
            install_requirements(build_dir, c)
            self.log_signal.emit("Requirements installed.\n")

            env = build_runtime_env(c, build_dir)
            self.log_signal.emit("Running lifecycle commands...\n")
            run_lifecycle_commands(build_dir, c, env)

            self.log_signal.emit("Generating nginx configuration...\n")
            generate_nginx_config(build_dir, c)

            url = f"http://{c.host}:{c.port}{c.health_endpoint}"
            self.log_signal.emit(f"Deployment SUCCESS. App will be available via server at {url}. (Note: Currently not spawning server process here, manage it globally!)\n")

            self.finished_signal.emit(True, str(build_dir))
        except Exception as e:
            self.log_signal.emit(f"ERROR: {str(e)}\n{traceback.format_exc()}\n")
            self.finished_signal.emit(False, "")

class CreateProjectScreen(QWidget):
    go_back = pyqtSignal()
    deployment_done = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.selected_path = None
        self.init_ui()

    def init_ui(self):
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(40, 40, 40, 40)
        self.main_layout.setSpacing(20)

        # Header
        head_layout = QHBoxLayout()
        back_btn = QPushButton("← Back")
        back_btn.clicked.connect(self.go_back_clicked)
        back_btn.setFixedWidth(80)
        
        header = QLabel("Add New Project")
        header.setObjectName("Header")
        
        head_layout.addWidget(back_btn)
        head_layout.addWidget(header)
        head_layout.addStretch()

        self.main_layout.addLayout(head_layout)

        # Controls
        ctrl_layout = QHBoxLayout()
        self.path_lbl = QLabel("No folder selected.")
        self.path_lbl.setObjectName("SubHeader")
        
        browse_btn = QPushButton("Select Project Folder")
        browse_btn.clicked.connect(self.browse_folder)
        
        self.deploy_btn = QPushButton("Start Deployment")
        self.deploy_btn.setObjectName("PrimaryButton")
        self.deploy_btn.setEnabled(False)
        self.deploy_btn.clicked.connect(self.start_deploy)

        ctrl_layout.addWidget(self.path_lbl)
        ctrl_layout.addStretch()
        ctrl_layout.addWidget(browse_btn)
        ctrl_layout.addWidget(self.deploy_btn)

        self.main_layout.addLayout(ctrl_layout)

        # Terminal Log
        self.terminal = QPlainTextEdit()
        self.terminal.setObjectName("Terminal")
        self.terminal.setReadOnly(True)
        self.main_layout.addWidget(self.terminal)

    def browse_folder(self):
        dir_path = QFileDialog.getExistingDirectory(self, "Select Project Root (containing .server/config.yaml)")
        if dir_path:
            self.selected_path = dir_path
            self.path_lbl.setText(f"Selected: {dir_path}")
            self.deploy_btn.setEnabled(True)

    def start_deploy(self):
        self.terminal.clear()
        self.deploy_btn.setEnabled(False)
        self.terminal.appendPlainText("Initialising deployment sequence...\n")
        
        self.thread = DeployThread(self.selected_path)
        self.thread.log_signal.connect(self.append_log)
        self.thread.finished_signal.connect(self.on_deploy_finished)
        self.thread.start()

    def append_log(self, text):
        self.terminal.insertPlainText(text)
        self.terminal.verticalScrollBar().setValue(self.terminal.verticalScrollBar().maximum())

    def on_deploy_finished(self, success, build_dir):
        if success:
            # We assume config.yaml parses fine here, let's grab the actual name
            from pathlib import Path
            from core.config import load_deploy_config
            try:
                c = load_deploy_config(Path(self.selected_path))
                state_manager.save_project(c.project_name, self.selected_path, build_dir)
            except:
                # Fallback if weirdness
                state_manager.save_project(Path(self.selected_path).name, self.selected_path, build_dir)
                
            self.terminal.insertPlainText("\n--- Done! ---")
            self.deployment_done.emit()
        else:
            self.terminal.insertPlainText("\n--- Failed ---")
            self.deploy_btn.setEnabled(True)

    def go_back_clicked(self):
        self.go_back.emit()
