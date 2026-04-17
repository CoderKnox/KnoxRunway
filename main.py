"""
Knox Dev — Production Grade Deployment Tool
Entry point: main.py

Usage:
    python main.py         → CLI deployment pipeline
    python main.py --ui    → Desktop GUI application
"""

import sys


def main():
    if "--ui" in sys.argv:
        from ui.main import main as run_ui
        run_ui()
    else:
        from tools.cli import DeploymentCLI
        cli = DeploymentCLI()
        cli.run()


if __name__ == "__main__":
    main()
