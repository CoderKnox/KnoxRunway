"""
Config Editor Screen — Raw YAML editor for .server/config.yaml.
"""

from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QPushButton, QPlainTextEdit, QMessageBox)
from PyQt6.QtCore import pyqtSignal
from pathlib import Path
import yaml


class ConfigScreen(QWidget):
    config_saved = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.config_file = None
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(15)

        header = QLabel("📝  Config Editor")
        header.setObjectName("Header")
        layout.addWidget(header)

        desc = QLabel("Edit .server/config.yaml directly. Changes are saved to the source project.")
        desc.setObjectName("SubHeader")
        desc.setWordWrap(True)
        layout.addWidget(desc)

        self.editor = QPlainTextEdit()
        self.editor.setObjectName("Terminal")
        layout.addWidget(self.editor)

        actions = QHBoxLayout()
        actions.addStretch()
        save_btn = QPushButton("Save Config")
        save_btn.setObjectName("PrimaryButton")
        save_btn.clicked.connect(self._save)
        actions.addWidget(save_btn)
        layout.addLayout(actions)

    def load_project(self, project_data):
        self.config_file = Path(project_data.get("config_path", "")) / ".server" / "config.yaml"
        if self.config_file.exists():
            self.editor.setPlainText(self.config_file.read_text(encoding="utf-8"))
        else:
            self.editor.setPlainText("# Config file not found!")

    def _save(self):
        if not self.config_file:
            return

        text = self.editor.toPlainText()
        try:
            yaml.safe_load(text)
        except Exception as e:
            QMessageBox.critical(self, "YAML Error", f"Invalid YAML:\n{e}")
            return

        self.config_file.write_text(text, encoding="utf-8")
        QMessageBox.information(self, "Saved", "Configuration saved successfully.")
        self.config_saved.emit()
