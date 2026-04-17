"""
Server Screen — Multi-worker process management with live terminals
and dynamic port addition.
"""

from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QPushButton, QPlainTextEdit, QTabWidget, QSpinBox)
from PyQt6.QtCore import pyqtSignal, QThread
from pathlib import Path
import subprocess
import yaml


class WorkerThread(QThread):
    log = pyqtSignal(int, str)
    finished = pyqtSignal(int)

    def __init__(self, build_dir, config_path, port):
        super().__init__()
        self.build_dir = Path(build_dir)
        self.config_path = Path(config_path)
        self.port = int(port)
        self.process = None
        self.is_running = True

    def run(self):
        try:
            from core.config import load_deploy_config
            from tools.environment.service import build_runtime_env
            from tools.server.service import build_server_cmd, _venv_python
            import subprocess as _sp

            c = load_deploy_config(self.config_path)
            c.port = self.port
            c.host = "127.0.0.1"

            # ── Venv check ──
            python = _venv_python(self.build_dir)
            if not python.exists():
                self.log.emit(self.port,
                    "[Error]: Virtual environment (.venv) not found.\n"
                    "Please go to the 'Environment' tab → 'Reset Environment', "
                    "then reinstall requirements.\n"
                )
                self.finished.emit(self.port)
                return

            # ── Package check ──
            manager = c.manager.lower()
            check = _sp.run(
                [str(python), "-c", f"import {manager}"],
                capture_output=True, text=True,
            )
            if check.returncode != 0:
                self.log.emit(self.port,
                    f"[Error]: '{manager}' is not installed in the virtual environment.\n"
                    "Please go to the 'Environment' tab and reinstall requirements,\n"
                    "or run the full deploy pipeline from the Overview screen.\n"
                )
                self.finished.emit(self.port)
                return

            env = build_runtime_env(c, self.build_dir)
            cmd = build_server_cmd(self.build_dir, c)

            self.log.emit(self.port, f"Starting {c.manager} on port {self.port}...\n$ {' '.join(cmd)}\n\n")

            self.process = subprocess.Popen(
                cmd, cwd=str(self.build_dir), env=env,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, bufsize=1, universal_newlines=True,
            )

            while self.is_running and self.process.poll() is None:
                line = self.process.stdout.readline()
                if line:
                    self.log.emit(self.port, line)

            if self.process:
                self.process.terminate()
                self.process.wait()
            self.log.emit(self.port, f"\n[Worker {self.port} Terminated]\n")
        except Exception as e:
            self.log.emit(self.port, f"\n[Error]: {e}\n")

        self.finished.emit(self.port)

    def stop(self):
        self.is_running = False
        if self.process:
            try:
                import subprocess
                subprocess.run(['taskkill', '/F', '/T', '/PID', str(self.process.pid)], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, 'CREATE_NO_WINDOW') else 0)
            except:
                pass
            try:
                self.process.terminate()
            except:
                pass


class WorkerPanel(QWidget):
    action = pyqtSignal(int, str)

    def __init__(self, port):
        super().__init__()
        self.port = port
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 10, 0, 0)

        ctrl = QHBoxLayout()

        self.status_dot = QLabel("●")
        self.status_dot.setStyleSheet("color: #f85149; font-size: 14px;")
        self.status_dot.setFixedWidth(20)

        lbl = QLabel(f"Port {self.port}")
        lbl.setStyleSheet("color: #e6edf3; font-size: 13px; font-weight: 600;")

        self.btn_start = QPushButton("▶ Start")
        self.btn_start.setObjectName("PrimaryButton")
        self.btn_stop = QPushButton("■ Stop")
        self.btn_stop.setObjectName("DangerButton")
        self.btn_stop.setVisible(False)
        self.btn_delete = QPushButton("Delete")
        self.btn_delete.setObjectName("DangerButton")

        self.btn_start.clicked.connect(lambda: self.action.emit(self.port, "start"))
        self.btn_stop.clicked.connect(lambda: self.action.emit(self.port, "stop"))
        self.btn_delete.clicked.connect(lambda: self.action.emit(self.port, "delete"))

        ctrl.addWidget(self.status_dot)
        ctrl.addWidget(lbl)
        ctrl.addStretch()
        ctrl.addWidget(self.btn_start)
        ctrl.addWidget(self.btn_stop)
        ctrl.addWidget(self.btn_delete)
        layout.addLayout(ctrl)

        self.terminal = QPlainTextEdit()
        self.terminal.setObjectName("Terminal")
        self.terminal.setReadOnly(True)
        layout.addWidget(self.terminal)

    def set_running(self, running):
        self.btn_start.setVisible(not running)
        self.btn_stop.setVisible(running)
        self.btn_delete.setVisible(True)
        if running:
            self.status_dot.setStyleSheet("color: #3fb950; font-size: 14px;")
        else:
            self.status_dot.setStyleSheet("color: #f85149; font-size: 14px;")


class ServerScreen(QWidget):

    def __init__(self):
        super().__init__()
        self.project_data = None
        self.threads = {}
        self.panels = {}
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(15)

        header = QLabel("🚀  Server Manager")
        header.setObjectName("Header")
        layout.addWidget(header)

        desc = QLabel("Manage server workers. Each port gets its own isolated terminal and process.")
        desc.setObjectName("SubHeader")
        desc.setWordWrap(True)
        layout.addWidget(desc)

        # Controls row: Add Port + Mass actions
        ctrl_row = QHBoxLayout()

        # Add port
        ctrl_row.addWidget(QLabel("New Port:"))
        self.port_input = QSpinBox()
        self.port_input.setRange(1024, 65535)
        self.port_input.setValue(8001)
        self.port_input.setFixedWidth(100)
        ctrl_row.addWidget(self.port_input)

        add_btn = QPushButton("+ Add Port")
        add_btn.setObjectName("InfoButton")
        add_btn.clicked.connect(self._add_port)
        ctrl_row.addWidget(add_btn)

        ctrl_row.addStretch()

        start_all = QPushButton("▶ Start All")
        start_all.setObjectName("PrimaryButton")
        start_all.clicked.connect(self.start_all)
        stop_all = QPushButton("■ Stop All")
        stop_all.setObjectName("DangerButton")
        stop_all.clicked.connect(self.stop_all)
        ctrl_row.addWidget(start_all)
        ctrl_row.addWidget(stop_all)
        layout.addLayout(ctrl_row)

        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)

    def load_project(self, project_data):
        self.stop_all()
        self.project_data = project_data
        self._rebuild_tabs()

    def _rebuild_tabs(self):
        self.tabs.clear()
        self.panels.clear()

        if not self.project_data:
            return

        config_path = Path(self.project_data.get("config_path", "")) / ".server" / "config.yaml"
        if not config_path.exists():
            return

        try:
            with open(config_path, "r", encoding="utf-8") as f:
                raw = yaml.safe_load(f)
            nginx = raw.get("NGINX", {})
            upstreams = nginx.get("load_balancer", {}).get("upstreams", [])
            ports = []
            for u in upstreams:
                if ":" in str(u):
                    ports.append(int(str(u).split(":")[-1]))
                else:
                    ports.append(int(u))
            if not ports:
                ports = [int(raw.get("RUNTIME", {}).get("port", 8000))]
        except:
            ports = [8000]

        for p in ports:
            self._create_tab(p)

        # Set spinbox to next available port
        if ports:
            self.port_input.setValue(max(ports) + 1)

    def _create_tab(self, port):
        if port in self.panels:
            return
        panel = WorkerPanel(port)
        panel.action.connect(self._handle_action)
        self.panels[port] = panel
        self.tabs.addTab(panel, f"Port {port}")

    def _add_port(self):
        """Dynamically add a new port tab and auto-start it."""
        port = self.port_input.value()
        if port in self.panels:
            # Switch to existing tab
            self.tabs.setCurrentWidget(self.panels[port])
            return
        self._create_tab(port)
        self.port_input.setValue(port + 1)
        # Auto-start and switch to new tab
        self.tabs.setCurrentWidget(self.panels[port])
        self._start_worker(port)

    def _handle_action(self, port, action):
        if action == "start":
            self._start_worker(port)
        elif action == "stop":
            self._stop_worker(port)
        elif action == "delete":
            self._delete_worker(port)

    def _delete_worker(self, port):
        self._stop_worker(port)
        if port in self.panels:
            panel = self.panels[port]
            idx = self.tabs.indexOf(panel)
            if idx != -1:
                self.tabs.removeTab(idx)
            panel.deleteLater()
            del self.panels[port]

    def _start_worker(self, port):
        if port in self.threads and self.threads[port].isRunning():
            return
        if not self.project_data:
            return
        t = WorkerThread(
            self.project_data.get("build_dir"),
            self.project_data.get("config_path"),
            port,
        )
        t.log.connect(self._on_log)
        t.finished.connect(self._on_finished)
        self.threads[port] = t
        self.panels[port].set_running(True)
        self.panels[port].terminal.clear()
        t.start()

    def _stop_worker(self, port):
        if port in self.threads:
            t = self.threads[port]
            if t.isRunning():
                t.stop()
                t.wait()
            del self.threads[port]
        if port in self.panels:
            self.panels[port].set_running(False)

    def start_all(self):
        for port in self.panels:
            self._start_worker(port)

    def stop_all(self):
        for port in list(self.threads.keys()):
            self._stop_worker(port)

    def _on_log(self, port, text):
        if port in self.panels:
            self.panels[port].terminal.insertPlainText(text)
            sb = self.panels[port].terminal.verticalScrollBar()
            sb.setValue(sb.maximum())

    def _on_finished(self, port):
        if port in self.panels:
            self.panels[port].set_running(False)
