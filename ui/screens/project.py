from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
                             QPushButton, QPlainTextEdit, QMessageBox, QSplitter,
                             QTabWidget)
from PyQt6.QtCore import pyqtSignal, QThread, Qt
import yaml
from pathlib import Path
from core.state import state_manager
import subprocess

class ServerThread(QThread):
    # Emit port along with string to identify which terminal gets the log
    log_signal = pyqtSignal(int, str)
    finished_signal = pyqtSignal(int)
    
    def __init__(self, build_dir, config_path, port):
        super().__init__()
        self.build_dir = Path(build_dir)
        self.config_path = Path(config_path)
        self.port = int(port)
        self.process = None
        self.is_running = True

    def run(self):
        from tools import config, environment, process
        import sys
        try:
            c = config.load_deploy_config(self.config_path)
            
            # OVERRIDE PORT FOR THIS SPECIFIC WORKER
            c.port = self.port
            # BIND LOCALLY for NGINX TO PROXY TO
            c.host = "127.0.0.1"

            env = environment.build_runtime_env(c, self.build_dir)
            
            manager = c.manager.lower()
            if manager == "gunicorn":
                cmd = process._gunicorn_cmd(self.build_dir, c)
            elif manager == "uvicorn":
                cmd = process._uvicorn_cmd(self.build_dir, c)
            elif manager == "daphne":
                cmd = process._daphne_cmd(self.build_dir, c)
            else:
                self.log_signal.emit(self.port, f"Unsupported manager: {manager}\n")
                self.finished_signal.emit(self.port)
                return

            self.log_signal.emit(self.port, f"Starting {manager} worker on port {self.port}...\nCommand: {' '.join(cmd)}\n\n")

            self.process = subprocess.Popen(
                cmd,
                cwd=str(self.build_dir),
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                universal_newlines=True
            )

            # Read stream continuously
            while self.is_running and self.process.poll() is None:
                line = self.process.stdout.readline()
                if line:
                    self.log_signal.emit(self.port, line)
            
            if self.process:
                self.process.terminate()
                self.process.wait()
            
            self.log_signal.emit(self.port, f"\n[Worker {self.port} Terminated]\n")

        except Exception as e:
            self.log_signal.emit(self.port, f"\n[Error]: {str(e)}\n")
        
        self.finished_signal.emit(self.port)

    def stop(self):
        self.is_running = False
        if self.process:
            try:
                self.process.terminate()
            except:
                pass

class WorkerPanel(QWidget):
    """A clean widget wrapping a single port's terminal and controls."""
    action_requested = pyqtSignal(int, str) # port, action ('start', 'stop', 'restart', 'kill')

    def __init__(self, port):
        super().__init__()
        self.port = port
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 10, 0, 0)
        
        # Controls
        ctrl = QHBoxLayout()
        port_lbl = QLabel(f"Worker Configuration: 127.0.0.1:{self.port}")
        port_lbl.setObjectName("SubHeader")
        
        self.btn_start = QPushButton("Start")
        self.btn_start.setObjectName("PrimaryButton")
        self.btn_stop = QPushButton("Stop")
        self.btn_restart = QPushButton("Restart")
        self.btn_kill = QPushButton("Kill (Native)")
        self.btn_kill.setObjectName("DangerButton")
        
        self.btn_start.clicked.connect(lambda: self.action_requested.emit(self.port, "start"))
        self.btn_stop.clicked.connect(lambda: self.action_requested.emit(self.port, "stop"))
        self.btn_restart.clicked.connect(lambda: self.action_requested.emit(self.port, "restart"))
        self.btn_kill.clicked.connect(lambda: self.action_requested.emit(self.port, "kill"))
        
        self.btn_stop.setEnabled(False)
        self.btn_restart.setEnabled(False)
        
        ctrl.addWidget(port_lbl)
        ctrl.addStretch()
        ctrl.addWidget(self.btn_start)
        ctrl.addWidget(self.btn_stop)
        ctrl.addWidget(self.btn_restart)
        ctrl.addWidget(self.btn_kill)
        
        layout.addLayout(ctrl)
        
        # Terminal
        self.terminal = QPlainTextEdit()
        self.terminal.setObjectName("Terminal")
        self.terminal.setReadOnly(True)
        layout.addWidget(self.terminal)

    def update_state(self, running):
        self.btn_start.setEnabled(not running)
        self.btn_stop.setEnabled(running)
        self.btn_restart.setEnabled(running)

    def append_log(self, text):
        self.terminal.insertPlainText(text)
        self.terminal.verticalScrollBar().setValue(self.terminal.verticalScrollBar().maximum())

class ProjectScreen(QWidget):
    go_back = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.project_data = None
        self.config_file = None
        self.worker_threads = {} # Dict[port: ServerThread]
        self.worker_panels = {}  # Dict[port: WorkerPanel]
        self.init_ui()

    def init_ui(self):
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(40, 20, 40, 20)
        self.main_layout.setSpacing(10)

        # Header
        head_layout = QHBoxLayout()
        back_btn = QPushButton("â† Back")
        back_btn.clicked.connect(self.handle_back)
        back_btn.setFixedWidth(80)
        
        self.header = QLabel("Project Config & Load Balancer")
        self.header.setObjectName("Header")
        
        self.del_btn = QPushButton("Delete")
        self.del_btn.setObjectName("DangerButton")
        self.del_btn.clicked.connect(self.delete_project)

        head_layout.addWidget(back_btn)
        head_layout.addWidget(self.header)
        head_layout.addStretch()
        head_layout.addWidget(self.del_btn)

        self.main_layout.addLayout(head_layout)

        # Splitter to hold Config Editor (Top) and Terminal (Bottom)
        splitter = QSplitter(Qt.Orientation.Vertical)

        # Top half: Config Editor
        top_widget = QWidget()
        top_layout = QVBoxLayout(top_widget)
        top_layout.setContentsMargins(0, 0, 0, 0)
        
        instruction = QLabel("Edit .server/config.yaml directly below. Add 'upstream_servers' under NGINX to enable multi-worker tabs.")
        instruction.setObjectName("SubHeader")
        top_layout.addWidget(instruction)

        self.editor = QPlainTextEdit()
        self.editor.setObjectName("Terminal") 
        top_layout.addWidget(self.editor)

        # Action cluster for Config
        save_layout = QHBoxLayout()
        save_layout.addStretch()
        self.save_btn = QPushButton("Save Config & Reload UI")
        self.save_btn.setObjectName("PrimaryButton")
        self.save_btn.clicked.connect(self.save_config)
        save_layout.addWidget(self.save_btn)
        top_layout.addLayout(save_layout)

        splitter.addWidget(top_widget)

        # Bottom half: Load Balancer Cluster
        bottom_widget = QWidget()
        self.bottom_layout = QVBoxLayout(bottom_widget)
        self.bottom_layout.setContentsMargins(0, 0, 0, 0)
        
        lbl_cluster = QLabel("Load Balancer Worker Cluster")
        lbl_cluster.setObjectName("Header")
        
        mass_controls = QHBoxLayout()
        mass_controls.addWidget(lbl_cluster)
        mass_controls.addStretch()
        btn_start_all = QPushButton("Start All")
        btn_start_all.setObjectName("PrimaryButton")
        btn_start_all.clicked.connect(self.start_all)
        btn_stop_all = QPushButton("Stop All")
        btn_stop_all.setObjectName("DangerButton")
        btn_stop_all.clicked.connect(self.stop_all)
        
        mass_controls.addWidget(btn_start_all)
        mass_controls.addWidget(btn_stop_all)
        
        self.bottom_layout.addLayout(mass_controls)

        self.tabs = QTabWidget()
        self.bottom_layout.addWidget(self.tabs)

        splitter.addWidget(bottom_widget)
        self.main_layout.addWidget(splitter)

    def load_project(self, project_data):
        self.stop_all()
        
        self.project_data = project_data
        name = project_data.get("name", "Project")
        self.header.setText(f"Managing: {name}")

        self.config_file = Path(project_data.get("config_path", "")) / ".server" / "config.yaml"
        if self.config_file.exists():
            with open(self.config_file, 'r', encoding='utf-8') as f:
                self.editor.setPlainText(f.read())
        else:
            self.editor.setPlainText("# Config file not found at expected path!")
        
        self.rebuild_tabs()

    def rebuild_tabs(self):
        # Clear existing
        self.tabs.clear()
        self.worker_panels.clear()
        
        if not self.config_file or not self.config_file.exists():
            return
            
        try:
            config = yaml.safe_load(self.editor.toPlainText())
            nginx = config.get("NGINX", {})
            upstreams = nginx.get("upstream_servers", [])
            # Extract ports from upstreams 
            ports = []
            for u in upstreams:
                if ":" in str(u):
                    ports.append(int(str(u).split(":")[-1]))
                else: 
                     ports.append(int(u))
                     
            if not ports:
                # Fallback to single port mode defined in SYSTEM
                sys_port = config.get("SYSTEM", {}).get("port", 8000)
                ports = [int(sys_port)]

            for p in ports:
                panel = WorkerPanel(p)
                panel.action_requested.connect(self.handle_worker_action)
                self.worker_panels[p] = panel
                self.tabs.addTab(panel, f"Worker {p}")
                
        except Exception as e:
            # Bad YAML, skip rebuilding tabs
            pass

    def handle_worker_action(self, port, action):
        if action == "start":
            self.start_worker(port)
        elif action == "stop":
            self.stop_worker(port)
        elif action == "restart":
            self.stop_worker(port)
            self.start_worker(port)
        elif action == "kill":
            self.stop_worker(port) # Kill is essentially hard stop here

    def start_worker(self, port):
        if port in self.worker_threads and self.worker_threads[port].isRunning():
            return # Already running
            
        build_dir = self.project_data.get("build_dir")
        thread = ServerThread(build_dir, self.config_file, port)
        thread.log_signal.connect(self.append_worker_log)
        thread.finished_signal.connect(self.on_worker_finished)
        
        self.worker_threads[port] = thread
        self.worker_panels[port].update_state(running=True)
        self.worker_panels[port].terminal.clear()
        
        thread.start()

    def stop_worker(self, port):
        if port in self.worker_threads:
            t = self.worker_threads[port]
            if t.isRunning():
                t.stop()
                t.wait()
            del self.worker_threads[port]
        if port in self.worker_panels:
            self.worker_panels[port].update_state(running=False)

    def start_all(self):
        for port in self.worker_panels.keys():
            self.start_worker(port)
            
        # Rebuild Nginx configs silently since cluster is alive
        from tools import process, config
        try:
            c = config.load_deploy_config(self.config_file)
            build_dir = Path(self.project_data.get("build_dir"))
            process.generate_nginx_config(build_dir, c)
        except:
             pass

    def stop_all(self):
        # We must cast the keys to a list to avoid runtime dictionary change errors
        foobar_ports = list(self.worker_threads.keys())
        for port in foobar_ports:
            self.stop_worker(port)

    def append_worker_log(self, port, text):
        if port in self.worker_panels:
            self.worker_panels[port].append_log(text)

    def on_worker_finished(self, port):
        if port in self.worker_panels:
            self.worker_panels[port].update_state(running=False)

    def save_config(self):
        if not self.config_file or not self.config_file.exists():
            QMessageBox.warning(self, "Error", "Config file missing.")
            return

        text = self.editor.toPlainText()
        try:
            yaml.safe_load(text)
        except Exception as e:
            QMessageBox.critical(self, "YAML Error", f"Invalid YAML formatting:\n{e}")
            return

        with open(self.config_file, 'w', encoding='utf-8') as f:
            f.write(text)

        QMessageBox.information(self, "Saved", "Configuration saved successfully. Worker tabs have been re-calculated based on NGINX upstreams.")
        self.rebuild_tabs()

    def delete_project(self):
        if self.project_data:
            self.stop_all()
            state_manager.delete_project(self.project_data.get("name"))
            self.go_back.emit()

    def handle_back(self):
        self.stop_all()
        self.go_back.emit()
