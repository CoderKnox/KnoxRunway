"""
Builder Screen — UI for file copying and build management.
"""

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QPlainTextEdit, QTreeView, QSplitter, QHeaderView
)
from PyQt6.QtCore import pyqtSignal, QThread, Qt
from PyQt6.QtGui import QFileSystemModel
from pathlib import Path


class BuildThread(QThread):
    log = pyqtSignal(str)
    done = pyqtSignal(bool, str)  # success, build_dir

    def __init__(self, config_path, is_rebuild=False):
        super().__init__()
        self.config_path = Path(config_path)
        self.is_rebuild = is_rebuild

    def run(self):
        import traceback

        try:
            from core.config import load_deploy_config
            from tools.builder.service import prepare_build_dir, copy_project_files

            self.log.emit("Loading configuration...\n")
            c = load_deploy_config(self.config_path)
            self.log.emit(f"Project: {c.project_name}\n")

            self.log.emit("Preparing build directory...\n")
            try:
                build_dir = prepare_build_dir(c.project_name, force_rebuild=self.is_rebuild)
            except FileExistsError as e:
                self.log.emit(f"\nERROR: Project with same name already exists ({e})\n")
                self.done.emit(False, "")
                return

            self.log.emit(f"Build dir: {build_dir}\n\n")

            self.log.emit("Copying project files...\n")
            count = copy_project_files(self.config_path, build_dir, c)
            self.log.emit(f"\nCopied {count} files.\n")

            self.done.emit(True, str(build_dir))
        except Exception as e:
            self.log.emit(f"\nERROR: {e}\n{traceback.format_exc()}\n")
            self.done.emit(False, "")


class BuilderScreen(QWidget):
    build_completed = pyqtSignal(str)  # build_dir

    def __init__(self):
        super().__init__()
        self.project_data = None
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(15)

        header = QLabel("📦  Builder")
        header.setObjectName("Header")
        layout.addWidget(header)

        desc = QLabel("Copy project files to the isolated build directory. Respects .server/ignore.txt patterns.")
        desc.setObjectName("SubHeader")
        desc.setWordWrap(True)
        layout.addWidget(desc)

        # Info panel
        self.info_lbl = QLabel("No project loaded.")
        self.info_lbl.setObjectName("SubHeader")
        layout.addWidget(self.info_lbl)

        # Controls
        ctrl = QHBoxLayout()
        ctrl.addStretch()
        
        self.build_btn = QPushButton("Build Project")
        self.build_btn.setObjectName("PrimaryButton")
        self.build_btn.clicked.connect(self.start_build)
        ctrl.addWidget(self.build_btn)

        self.rebuild_btn = QPushButton("Rebuild Project")
        self.rebuild_btn.setObjectName("DangerButton")
        self.rebuild_btn.clicked.connect(self.start_rebuild)
        ctrl.addWidget(self.rebuild_btn)
        
        layout.addLayout(ctrl)

        # Side-by-side content area
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(10)
        splitter.setStyleSheet("QSplitter::handle { background: transparent; }")

        # Left: Project Directory Viewer
        left_widget = QWidget()
        left_col = QVBoxLayout(left_widget)
        left_col.setContentsMargins(0, 0, 0, 0)
        
        tree_label = QLabel("BUILD DIRECTORY")
        tree_label.setObjectName("SectionLabel")
        left_col.addWidget(tree_label)

        self.tree_view = QTreeView()
        self.tree_view.setObjectName("Terminal")  # Borrow styling
        self.tree_model = QFileSystemModel()
        self.tree_view.setModel(self.tree_model)
        
        self.tree_view.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree_view.setHeaderHidden(True)
        # Hide standard file model columns (size, type, date)
        self.tree_view.setColumnHidden(1, True)
        self.tree_view.setColumnHidden(2, True)
        self.tree_view.setColumnHidden(3, True)
        left_col.addWidget(self.tree_view)
        
        splitter.addWidget(left_widget)

        # Right: Terminal
        right_widget = QWidget()
        right_col = QVBoxLayout(right_widget)
        right_col.setContentsMargins(0, 0, 0, 0)
        
        term_label = QLabel("CONSOLE")
        term_label.setObjectName("SectionLabel")
        right_col.addWidget(term_label)

        self.terminal = QPlainTextEdit()
        self.terminal.setObjectName("Terminal")
        self.terminal.setReadOnly(True)
        right_col.addWidget(self.terminal)

        splitter.addWidget(right_widget)
        splitter.setSizes([500, 500])  # Force initial equal width
        layout.addWidget(splitter, stretch=1)

    def load_project(self, project_data):
        self.project_data = project_data
        self._update_ui_state()

    def _update_ui_state(self):
        if not self.project_data:
            return

        src = self.project_data.get("config_path", "?")
        dst = self.project_data.get("build_dir", "")
        dst_path = Path(dst) if dst else None
        
        is_built = dst_path and dst_path.exists()
        
        self.info_lbl.setText(f"Source: {src}  →  Build: {dst if is_built else 'not built yet'}")
        
        if is_built:
            self.build_btn.setVisible(False)
            self.rebuild_btn.setVisible(True)
            
            # Rebuilding can confuse the file watcher if path is deleted & recreated.
            # Force refresh by resetting the model connection
            self.tree_view.setModel(None)
            self.tree_view.setModel(self.tree_model)
            
            # Re-apply column UI rules since setModel resets them
            self.tree_view.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
            self.tree_view.setColumnHidden(1, True)
            self.tree_view.setColumnHidden(2, True)
            self.tree_view.setColumnHidden(3, True)

            self.tree_model.setRootPath(dst)
            self.tree_view.setRootIndex(self.tree_model.index(dst))
        else:
            self.build_btn.setVisible(True)
            self.rebuild_btn.setVisible(False)
            self.tree_view.setModel(None)

    def start_build(self):
        self._run_build(is_rebuild=False)

    def start_rebuild(self):
        self._run_build(is_rebuild=True)

    def _run_build(self, is_rebuild):
        if not self.project_data:
            return
        self.terminal.clear()
        self.build_btn.setEnabled(False)
        self.rebuild_btn.setEnabled(False)

        self.thread = BuildThread(self.project_data.get("config_path"), is_rebuild=is_rebuild)
        self.thread.log.connect(lambda t: self.terminal.insertPlainText(t))
        self.thread.done.connect(self._on_done)
        self.thread.start()

    def _on_done(self, success, build_dir):
        self.build_btn.setEnabled(True)
        self.rebuild_btn.setEnabled(True)
        if success:
            self.terminal.insertPlainText("\n✔ Build complete.\n")
            if build_dir:
                self.project_data["build_dir"] = build_dir
            self._update_ui_state()
            self.build_completed.emit(build_dir)
        else:
            self.terminal.insertPlainText("\n✘ Build failed.\n")
            self._update_ui_state()
