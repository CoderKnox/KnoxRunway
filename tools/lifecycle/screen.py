"""
Lifecycle Screen — Quick-action Django commands + interactive terminal.
"""

from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QPushButton, QPlainTextEdit, QFrame, QSplitter,
                             QLineEdit, QScrollArea, QApplication)
from PyQt6.QtCore import pyqtSignal, Qt, QProcess
from pathlib import Path
import yaml


class InteractiveTerminal(QPlainTextEdit):
    """An interactive terminal component directly behaving like a console"""
    def __init__(self):
        super().__init__()
        self.setObjectName("Terminal")
        # Give it a distinctive terminal look
        self.setStyleSheet("font-family: Consolas, monospace; background: #0d1117; color: #c9d1d9;")
        
        self.process = QProcess(self)
        self.process.readyReadStandardOutput.connect(self._read_output)
        self.process.readyReadStandardError.connect(self._read_error)
        
        self.command_start_pos = 0
        self.current_build_dir = None

        self.process.start("cmd.exe")

        app = QApplication.instance()
        if app:
            app.aboutToQuit.connect(self._cleanup_process)

    def _cleanup_process(self):
        if self.process and self.process.state() == QProcess.ProcessState.Running:
            self.process.kill()
            self.process.waitForFinished(200)

    def load_environment(self, build_dir: Path, quiet: bool = False):
        self.current_build_dir = build_dir
        if not quiet:
            self.clear()
            
        if self.process.state() == QProcess.ProcessState.Running:
            self.process.kill()
            self.process.waitForFinished(200)
            
        self.process.start("cmd.exe")
        
        d = str(build_dir).replace('\\', '\\\\')
        self.run_command(f'cd /d "{d}"')
        
        activate_script = build_dir / ".venv" / "Scripts" / "activate.bat"
        if activate_script.exists():
            self.run_command(f'"{activate_script}"')
            if not quiet:
                self.insertPlainText(f"--- Terminal connected to {build_dir.name} ---\n")
        else:
            if not quiet:
                self.insertPlainText(f"--- Terminal connected to {build_dir.name} (No venv found) ---\n")
            
        # Give process a moment to write initial path prompt
        import time
        self.process.waitForReadyRead(50)
        self.command_start_pos = self.textCursor().position()

    def run_command(self, cmd_str: str):
        if self.process.state() == QProcess.ProcessState.Running:
            # cmd.exe already echoes piped input, so we just write.
            self.process.write((cmd_str + "\n").encode("utf-8"))

    def _read_output(self):
        data = self.process.readAllStandardOutput().data().decode("utf-8", errors="replace")
        
        if '\x0c' in data:  # Form feed (clear screen equivalent in some tools)
            self.clear()
            data = data.replace('\x0c', '')
            
        cursor = self.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self.setTextCursor(cursor)
        
        self.insertPlainText(data)
        self.ensureCursorVisible()
        self.command_start_pos = self.textCursor().position()

    def _read_error(self):
        data = self.process.readAllStandardError().data().decode("utf-8", errors="replace")
        cursor = self.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self.setTextCursor(cursor)
        
        self.insertPlainText(data)
        self.ensureCursorVisible()
        self.command_start_pos = self.textCursor().position()

    def keyPressEvent(self, event):
        # Handle Ctrl+C for interrupt (if no text is highlighted)
        if event.key() == Qt.Key.Key_C and (event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            if not self.textCursor().hasSelection():
                self.insertPlainText("^C\n")
                if self.current_build_dir:
                    self.load_environment(self.current_build_dir, quiet=True)
                return
            else:
                super().keyPressEvent(event)
                return

        # Auto-jump cursor to end when typing
        if event.text() and not (event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            cursor = self.textCursor()
            if cursor.position() < self.command_start_pos:
                cursor.movePosition(cursor.MoveOperation.End)
                self.setTextCursor(cursor)

        # Prevent editing earlier text via backspace/left
        if event.key() in (Qt.Key.Key_Backspace, Qt.Key.Key_Left):
            if self.textCursor().position() <= self.command_start_pos:
                return
                
        if event.key() == Qt.Key.Key_Return:
            cursor = self.textCursor()
            cursor.movePosition(cursor.MoveOperation.End)
            self.setTextCursor(cursor)
            
            cursor.setPosition(self.command_start_pos, cursor.MoveMode.KeepAnchor)
            cmd = cursor.selectedText()
            
            # Simulated cls interception
            if cmd.strip().lower() == "cls":
                self.clear()
                self.process.write((cmd + "\n").encode("utf-8"))
                return
            
            cursor.movePosition(cursor.MoveOperation.End)
            self.setTextCursor(cursor)
            self.insertPlainText("\n")
            
            self.process.write((cmd + "\n").encode("utf-8"))
            self.command_start_pos = self.textCursor().position()
            return
            
        super().keyPressEvent(event)

    def closeEvent(self, event):
        self._cleanup_process()
        super().closeEvent(event)


class LifecycleScreen(QWidget):
    def __init__(self):
        super().__init__()
        self.project_data = None
        self.commands = []
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(15)

        header = QLabel("⚙️  Lifecycle Manager")
        header.setObjectName("Header")
        layout.addWidget(header)

        desc = QLabel("Run useful Django commands and custom lifecycle hooks interactively.")
        desc.setObjectName("SubHeader")
        desc.setWordWrap(True)
        layout.addWidget(desc)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setSizePolicy(
            splitter.sizePolicy().Policy.Expanding,
            splitter.sizePolicy().Policy.Expanding
        )
        
        # Left widget containing commands (Scrollable)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("background: transparent;")

        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 5, 15, 0)
        left_layout.setSpacing(15)
        
        cmds_label = QLabel("COMMANDS")
        cmds_label.setObjectName("SectionLabel")
        left_layout.addWidget(cmds_label)

        self.cmd_list_layout = QVBoxLayout()
        self.cmd_list_layout.setSpacing(10)
        left_layout.addLayout(self.cmd_list_layout)
        
        left_layout.addStretch()  # pushes items to top
        scroll.setWidget(left_widget)

        # Right widget (Terminal)
        self.terminal = InteractiveTerminal()
        
        splitter.addWidget(scroll)
        splitter.addWidget(self.terminal)
        
        splitter.setSizes([450, 600])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)

        layout.addWidget(splitter)

    def load_project(self, project_data):
        self.project_data = project_data
        
        # Re-initialize terminal environment
        build_dir = Path(project_data.get("build_dir", ""))
        self.terminal.load_environment(build_dir)

        # Standard Useful Commands
        self.commands = [
            {"title": "Make Migrations", "cmd": "python manage.py makemigrations"},
            {"title": "Migrate", "cmd": "python manage.py migrate"},
            {"title": "Collect Static", "cmd": "python manage.py collectstatic --noinput"},
            {"title": "Create Superuser", "cmd": "python manage.py createsuperuser"},
            {"title": "Django Shell", "cmd": "python manage.py shell"},
        ]

        # Config Lifecycle Commands
        config_path = Path(project_data.get("config_path", "")) / ".server" / "config.yaml"
        if config_path.exists():
            try:
                with open(config_path, "r", encoding="utf-8") as f:
                    raw = yaml.safe_load(f)
                    
                cfg_cmds = raw.get("LIFECYCLE", {}).get("pre_start_commands", [])
                for cmd in cfg_cmds:
                    self.commands.append({"title": "Config Hook", "cmd": cmd})
            except Exception as e:
                pass

        self._rebuild_cmd_list()

    def _rebuild_cmd_list(self):
        while self.cmd_list_layout.count():
            item = self.cmd_list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        for cmd_info in self.commands:
            title = cmd_info.get("title", "Command")
            cmd = cmd_info.get("cmd", "")

            row = QFrame()
            row.setObjectName("Panel")
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(15, 12, 15, 12)

            text_layout = QVBoxLayout()
            text_layout.setSpacing(2)
            
            title_lbl = QLabel(title)
            title_lbl.setObjectName("Header")
            title_lbl.setStyleSheet("font-size: 14px; font-weight: bold;")
            
            cmd_lbl = QLabel(f"$ {cmd}")
            cmd_lbl.setObjectName("SubHeader")
            cmd_lbl.setStyleSheet("font-family: Consolas, monospace; color: #8b949e;")
            cmd_lbl.setWordWrap(True)

            text_layout.addWidget(title_lbl)
            text_layout.addWidget(cmd_lbl)

            run_btn = QPushButton("Run")
            run_btn.setObjectName("PrimaryButton")
            run_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            run_btn.clicked.connect(lambda _, c=cmd: self.terminal.run_command(c))

            row_layout.addLayout(text_layout)
            row_layout.addStretch()
            row_layout.addWidget(run_btn, alignment=Qt.AlignmentFlag.AlignVCenter)
            
            self.cmd_list_layout.addWidget(row)
