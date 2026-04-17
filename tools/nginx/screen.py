"""
Nginx Screen - Reverse proxy and load balancer controls.
"""

import shutil
import subprocess
import traceback
import zipfile
from pathlib import Path

import yaml
from PyQt6.QtCore import QThread, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)


class NginxThread(QThread):
    log = pyqtSignal(str)
    done = pyqtSignal(bool)

    def __init__(self, build_dir: str):
        super().__init__()
        self.build_dir = Path(build_dir)
        self._active = True
        self._nginx_dir = None

    def _ensure_local_nginx(self) -> Path:
        server_dir = self.build_dir / ".server"
        server_dir.mkdir(exist_ok=True, parents=True)
        nginx_dir = server_dir / "nginx"
        nginx_exe = nginx_dir / "nginx.exe"
        if nginx_exe.exists():
            return nginx_dir

        self.log.emit("Nginx local package not found in build/.server. Extracting...\n")
        zip_path = Path(__file__).parent.parent / "nginx.zip"
        if not zip_path.exists():
            raise FileNotFoundError(f"Nginx bundle not found: {zip_path}")

        for old in server_dir.glob("nginx-*"):
            if old.is_dir():
                shutil.rmtree(old, ignore_errors=True)

        with zipfile.ZipFile(zip_path, "r") as zip_ref:
            zip_ref.extractall(server_dir)

        extracted = [p for p in server_dir.glob("nginx-*") if p.is_dir()]
        if not extracted:
            raise RuntimeError("Nginx extraction failed: no nginx-* folder was created.")

        if nginx_dir.exists():
            shutil.rmtree(nginx_dir, ignore_errors=True)
        extracted[0].rename(nginx_dir)
        self.log.emit("Nginx successfully extracted locally.\n")
        return nginx_dir

    def _nginx_paths(self):
        if self._nginx_dir is None:
            self._nginx_dir = self._ensure_local_nginx()
        nginx_exe = self._nginx_dir / "nginx.exe"
        nginx_conf = self.build_dir / "nginx.conf"
        return nginx_exe, nginx_conf, self._nginx_dir

    def run(self):
        try:
            nginx_exe, nginx_conf, nginx_dir = self._nginx_paths()
            if not nginx_conf.exists():
                self.log.emit("[Error] nginx.conf not found. Generate config first.\n")
                self.done.emit(False)
                return
            if not nginx_exe.exists():
                self.log.emit(f"[Error] Nginx executable missing: {nginx_exe}\n")
                self.done.emit(False)
                return

            prefix = str(nginx_dir.absolute())
            conf = str(nginx_conf.absolute())
            self.log.emit("\n========================================\n")
            self.log.emit("--- STARTING NGINX ---\n")
            self.log.emit("========================================\n")
            self.log.emit(f"> Config: {nginx_conf}\n")
            self.log.emit(f"> Exec: {nginx_exe}\n")
            self.log.emit(f"> Prefix: {nginx_dir}\n")

            # Validate config before start.
            test_proc = subprocess.run(
                [str(nginx_exe), "-p", prefix, "-c", conf, "-t"],
                capture_output=True,
                text=True,
                cwd=str(self.build_dir.absolute()),
            )
            if test_proc.returncode != 0:
                self.log.emit(
                    "[Error] Nginx configuration test failed:\n"
                    f"{test_proc.stderr}\n{test_proc.stdout}\n"
                )
                self.done.emit(False)
                return

            start_proc = subprocess.run(
                [str(nginx_exe), "-p", prefix, "-c", conf],
                capture_output=True,
                text=True,
                cwd=str(self.build_dir.absolute()),
            )
            if start_proc.returncode != 0:
                self.log.emit(
                    f"[Error] Nginx failed to start (code {start_proc.returncode}):\n"
                    f"{start_proc.stderr}\n{start_proc.stdout}\n"
                )
                self.done.emit(False)
                return

            self.log.emit("Nginx started successfully in background.\n")
            while self._active:
                self.msleep(700)
        except Exception as exc:
            self.log.emit(f"\n[Error] {exc}\n{traceback.format_exc()}\n")
            self.done.emit(False)
            return

        self.log.emit("\n[Nginx Thread Stopped]\n")
        self.done.emit(True)

    def stop(self):
        self._active = False
        try:
            nginx_exe, nginx_conf, nginx_dir = self._nginx_paths()
            subprocess.run(
                [
                    str(nginx_exe.absolute()),
                    "-p",
                    str(nginx_dir.absolute()),
                    "-c",
                    str(nginx_conf.absolute()),
                    "-s",
                    "quit",
                ],
                capture_output=True,
                text=True,
                cwd=str(self.build_dir.absolute()),
            )
        except Exception:
            pass


class NginxScreen(QWidget):
    def __init__(self):
        super().__init__()
        self.project_data = None
        self.upstreams = []
        self.nginx_thread = None
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(15)

        header = QLabel("Nginx Load Balancer")
        header.setObjectName("Header")
        layout.addWidget(header)

        desc = QLabel(
            "Configure reverse proxy, domain, load balancing method, and upstream workers."
        )
        desc.setObjectName("SubHeader")
        desc.setWordWrap(True)
        layout.addWidget(desc)

        self.status_lbl = QLabel("Status: idle")
        self.status_lbl.setObjectName("SubHeader")
        layout.addWidget(self.status_lbl)

        domain_row = QHBoxLayout()
        domain_row.addWidget(QLabel("Domain:"))
        self.domain_input = QLineEdit()
        self.domain_input.setPlaceholderText("erp.prod")
        domain_row.addWidget(self.domain_input)
        layout.addLayout(domain_row)

        cfg_row = QHBoxLayout()
        cfg_row.addWidget(QLabel("Method:"))
        self.method_combo = QComboBox()
        self.method_combo.addItems(["round_robin", "least_conn", "ip_hash"])
        cfg_row.addWidget(self.method_combo)
        cfg_row.addSpacing(30)

        cfg_row.addWidget(QLabel("Port:"))
        self.port_input = QSpinBox()
        self.port_input.setRange(1024, 65535)
        self.port_input.setValue(8001)
        cfg_row.addWidget(self.port_input)

        add_btn = QPushButton("+ Add Port")
        add_btn.setObjectName("InfoButton")
        add_btn.clicked.connect(self._add_upstream)
        cfg_row.addWidget(add_btn)
        cfg_row.addStretch()
        layout.addLayout(cfg_row)

        self.upstream_list = QVBoxLayout()
        layout.addLayout(self.upstream_list)

        actions = QHBoxLayout()
        self.start_btn = QPushButton("Start Nginx")
        self.start_btn.setObjectName("PrimaryButton")
        self.start_btn.clicked.connect(self._start_nginx)
        actions.addWidget(self.start_btn)

        self.stop_btn = QPushButton("Stop Nginx")
        self.stop_btn.setObjectName("DangerButton")
        self.stop_btn.clicked.connect(self._stop_nginx)
        self.stop_btn.setVisible(False)
        actions.addWidget(self.stop_btn)

        actions.addStretch()

        test_btn = QPushButton("Test Config")
        test_btn.setObjectName("InfoButton")
        test_btn.clicked.connect(self._test_config)
        actions.addWidget(test_btn)

        gen_btn = QPushButton("Generate nginx.conf")
        gen_btn.setObjectName("InfoButton")
        gen_btn.clicked.connect(self._generate)
        actions.addWidget(gen_btn)
        layout.addLayout(actions)

        preview_lbl = QLabel("GENERATED CONFIG / LOGS")
        preview_lbl.setObjectName("SectionLabel")
        layout.addWidget(preview_lbl)

        self.preview = QPlainTextEdit()
        self.preview.setObjectName("Terminal")
        self.preview.setReadOnly(True)
        layout.addWidget(self.preview)

    def _append(self, text: str):
        self.preview.insertPlainText(text)
        sb = self.preview.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _set_status(self, text: str):
        self.status_lbl.setText(f"Status: {text}")

    def stop(self):
        self._stop_nginx()

    def load_project(self, project_data):
        self.stop()
        self.project_data = project_data
        self.upstreams = []
        self._clear_upstream_ui()

        config_path = Path(project_data.get("config_path", "")) / ".server" / "config.yaml"
        if config_path.exists():
            try:
                with open(config_path, "r", encoding="utf-8") as f:
                    raw = yaml.safe_load(f) or {}
                nginx = raw.get("NGINX", {})
                self.domain_input.setText(nginx.get("domain", ""))
                lb = nginx.get("load_balancer", {})
                method = lb.get("method", "round_robin")
                idx = self.method_combo.findText(method)
                if idx >= 0:
                    self.method_combo.setCurrentIndex(idx)
                self.upstreams = [str(u) for u in lb.get("upstreams", [])]
            except Exception:
                pass

        self._rebuild_upstream_ui()
        nginx_conf = Path(project_data.get("build_dir", "")) / "nginx.conf"
        if nginx_conf.exists():
            self.preview.setPlainText(nginx_conf.read_text(encoding="utf-8"))
        else:
            self.preview.clear()
        self._set_status("idle")

    def _validate_config_input(self) -> bool:
        if not self.project_data:
            return False
        if not self.upstreams:
            QMessageBox.warning(self, "Nginx", "Add at least one upstream port.")
            return False
        return True

    def _add_upstream(self):
        port = self.port_input.value()
        entry = f"127.0.0.1:{port}"
        if entry not in self.upstreams:
            self.upstreams.append(entry)
            self._rebuild_upstream_ui()
            self.port_input.setValue(port + 1)

    def _remove_upstream(self, entry):
        if entry in self.upstreams:
            self.upstreams.remove(entry)
            self._rebuild_upstream_ui()

    def _clear_upstream_ui(self):
        while self.upstream_list.count():
            item = self.upstream_list.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def _rebuild_upstream_ui(self):
        self._clear_upstream_ui()
        row_widget = QWidget()
        row = QHBoxLayout(row_widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        for upstream in self.upstreams:
            chip = QFrame()
            chip.setStyleSheet(
                "background: #21262d; border: 1px solid #30363d; border-radius: 12px;"
            )
            chip_row = QHBoxLayout(chip)
            chip_row.setContentsMargins(10, 4, 10, 4)
            label = QLabel(upstream)
            label.setStyleSheet("color: #c9d1d9; border: none; font-size: 11px;")
            remove_btn = QPushButton("x")
            remove_btn.setStyleSheet("color: #f85149; border: none; font-weight: bold; font-size: 11px;")
            remove_btn.setFixedSize(14, 14)
            remove_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            remove_btn.clicked.connect(lambda _, e=upstream: self._remove_upstream(e))
            chip_row.addWidget(label)
            chip_row.addWidget(remove_btn)
            row.addWidget(chip)

        if self.upstreams:
            row.addStretch()
            self.upstream_list.addWidget(row_widget)

    def _build_runtime_nginx_paths(self):
        build_dir = Path(self.project_data.get("build_dir", ""))
        nginx_conf = build_dir / "nginx.conf"
        nginx_dir = build_dir / ".server" / "nginx"
        nginx_exe = nginx_dir / "nginx.exe"
        return build_dir, nginx_conf, nginx_exe, nginx_dir

    def _generate(self):
        if not self._validate_config_input():
            return False

        from core.config import load_deploy_config
        from tools.nginx.service import generate_nginx_config

        config_path = Path(self.project_data.get("config_path", ""))
        build_dir_raw = self.project_data.get("build_dir", "")
        if not build_dir_raw:
            self._append("Error: build directory is missing.\n")
            return False
        build_dir = Path(build_dir_raw)
        build_dir.mkdir(parents=True, exist_ok=True)

        try:
            config = load_deploy_config(config_path)
            if config.nginx is None:
                config._raw["NGINX"] = {}
            config._raw["NGINX"]["domain"] = self.domain_input.text().strip()
            config._raw["NGINX"]["load_balancer"] = {
                "method": self.method_combo.currentText(),
                "upstreams": self.upstreams,
            }

            path = generate_nginx_config(build_dir, config)
            if path and path.exists():
                self.preview.setPlainText(path.read_text(encoding="utf-8"))
                self._append("\n[OK] nginx.conf generated.\n")
                return True
        except Exception as exc:
            self.preview.setPlainText(f"Error: {exc}")
        return False

    def _test_config(self):
        if not self._generate():
            return
        _, nginx_conf, nginx_exe, nginx_dir = self._build_runtime_nginx_paths()
        if not nginx_exe.exists():
            self._append("[Info] nginx executable not extracted yet. Start Nginx once to extract bundle.\n")
            return

        proc = subprocess.run(
            [
                str(nginx_exe.absolute()),
                "-p",
                str(nginx_dir.absolute()),
                "-c",
                str(nginx_conf.absolute()),
                "-t",
            ],
            capture_output=True,
            text=True,
            cwd=str(Path(self.project_data.get("build_dir", "")).absolute()),
        )
        if proc.returncode == 0:
            self._append("[OK] Nginx configuration test passed.\n")
        else:
            self._append(
                f"[FAIL] Nginx configuration test failed (code {proc.returncode}).\n"
                f"{proc.stderr}\n{proc.stdout}\n"
            )

    def _start_nginx(self):
        if self.nginx_thread and self.nginx_thread.isRunning():
            return
        if not self._generate():
            return

        self.start_btn.setVisible(False)
        self.stop_btn.setVisible(True)
        self._set_status("starting")

        self.nginx_thread = NginxThread(self.project_data.get("build_dir", ""))
        self.nginx_thread.log.connect(self._append)
        self.nginx_thread.done.connect(self._on_nginx_done)
        self.nginx_thread.start()

    def _stop_nginx(self):
        if self.nginx_thread and self.nginx_thread.isRunning():
            self._set_status("stopping")
            self.nginx_thread.stop()
            self.nginx_thread.wait()
        self.start_btn.setVisible(True)
        self.stop_btn.setVisible(False)
        self._set_status("idle")

    def _on_nginx_done(self, clean_stop: bool):
        self.start_btn.setVisible(True)
        self.stop_btn.setVisible(False)
        self._set_status("idle" if clean_stop else "failed")
