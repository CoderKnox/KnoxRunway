from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
                             QPushButton, QGridLayout, QFrame, QSizePolicy)
from PyQt6.QtCore import Qt, pyqtSignal
from core.state import state_manager

class HomeScreen(QWidget):
    # Signal emitted when a specific project is selected
    project_selected = pyqtSignal(dict)
    # Signal emitted when "Add Project" is clicked
    add_project_requested = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.init_ui()

    def init_ui(self):
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(40, 40, 40, 40)
        self.main_layout.setSpacing(30)

        # Header
        header = QLabel("Hosted Projects")
        header.setObjectName("Header")
        
        sub_header = QLabel("Manage your Knox deployed applications.")
        sub_header.setObjectName("SubHeader")
        
        head_layout = QVBoxLayout()
        head_layout.addWidget(header)
        head_layout.addWidget(sub_header)
        head_layout.setSpacing(5)
        
        self.main_layout.addLayout(head_layout)

        # Grid for cards
        self.grid_widget = QWidget()
        self.grid_layout = QGridLayout(self.grid_widget)
        self.grid_layout.setSpacing(20)
        
        self.main_layout.addWidget(self.grid_widget)
        self.main_layout.addStretch()

        self.reload_projects()

    def reload_projects(self):
        # Clear existing grid
        for i in reversed(range(self.grid_layout.count())): 
            widget = self.grid_layout.itemAt(i).widget()
            if widget is not None:
                widget.setParent(None)

        projects = state_manager.get_projects()
        
        row, col = 0, 0
        for proj in projects:
            card = self.create_project_card(proj)
            self.grid_layout.addWidget(card, row, col)
            col += 1
            if col > 2:
                col = 0
                row += 1

        # Add "Add New Project" card at the end
        add_card = self.create_add_card()
        self.grid_layout.addWidget(add_card, row, col)

    def create_project_card(self, proj_data):
        card = QFrame()
        card.setObjectName("ProjectCard")
        card.setFixedSize(300, 180)
        
        # Enable hover stylings
        card.setAttribute(Qt.WidgetAttribute.WA_Hover)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 20, 20, 20)
        
        name_label = QLabel(proj_data.get("name", "Unknown"))
        name_label.setObjectName("CardTitle")
        
        status_label = QLabel(f"Status: {proj_data.get('status', 'Stopped')}")
        status_label.setObjectName("CardSubtitle")
        
        path_label = QLabel(proj_data.get("config_path", ""))
        path_label.setObjectName("CardSubtitle")
        path_label.setWordWrap(True)

        view_btn = QPushButton("Manage")
        view_btn.clicked.connect(lambda _, p=proj_data: self.project_selected.emit(p))

        layout.addWidget(name_label)
        layout.addWidget(status_label)
        layout.addWidget(path_label)
        layout.addStretch()
        layout.addWidget(view_btn)

        return card

    def create_add_card(self):
        card = QFrame()
        card.setObjectName("AddCard")
        card.setFixedSize(300, 180)
        card.setAttribute(Qt.WidgetAttribute.WA_Hover)

        layout = QVBoxLayout(card)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        icon = QLabel("+")
        icon.setObjectName("CardIcon")
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        text = QLabel("Add New Project")
        text.setObjectName("CardTitle")
        text.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # Make the whole card clickable or add a button wrapper
        btn = QPushButton("Create")
        btn.setObjectName("PrimaryButton")
        btn.clicked.connect(self.add_project_requested.emit)

        layout.addWidget(icon)
        layout.addWidget(text)
        layout.addWidget(btn)

        return card
