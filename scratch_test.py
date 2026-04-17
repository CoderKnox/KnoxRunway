import sys
import subprocess
import time
import ctypes
from PyQt6.QtWidgets import QApplication, QWidget, QVBoxLayout, QPushButton

class App(QWidget):
    def __init__(self):
        super().__init__()
        self.resize(800, 600)
        layout = QVBoxLayout(self)
        
        self.container = QWidget()
        layout.addWidget(self.container)
        
        # Start cmd
        # CREATE_NEW_CONSOLE = 0x00000010
        self.proc = subprocess.Popen(["cmd.exe"], creationflags=0x00000010)
        time.sleep(0.5)  # give it time to spawn
        
        # Find the window handle
        hwnd = ctypes.windll.user32.FindWindowW("ConsoleWindowClass", None)
        # Note: FindWindowW might find another console window. We should pass a unique title.
        
        if hwnd:
            ctypes.windll.user32.SetParent(hwnd, int(self.container.winId()))
            
            # Remove border/caption
            style = ctypes.windll.user32.GetWindowLongW(hwnd, -16)
            style = style & ~0x00C00000 # WS_CAPTION
            style = style & ~0x00040000 # WS_SIZEBOX
            ctypes.windll.user32.SetWindowLongW(hwnd, -16, style)
            
            # Resize
            ctypes.windll.user32.SetWindowPos(hwnd, 0, 0, 0, 800, 600, 0x0020)

app = QApplication(sys.argv)
w = App()
w.show()
sys.exit(app.exec())
