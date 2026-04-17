"""
Console UI utilities - Provides rich, colored terminal output for the deployment tool.
"""

import sys
import time
from typing import Optional


# ANSI color codes
class Colors:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"

    # Foreground
    BLACK = "\033[30m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN = "\033[36m"
    WHITE = "\033[37m"
    BRIGHT_BLACK = "\033[90m"
    BRIGHT_RED = "\033[91m"
    BRIGHT_GREEN = "\033[92m"
    BRIGHT_YELLOW = "\033[93m"
    BRIGHT_BLUE = "\033[94m"
    BRIGHT_MAGENTA = "\033[95m"
    BRIGHT_CYAN = "\033[96m"
    BRIGHT_WHITE = "\033[97m"

    # Background
    BG_BLACK = "\033[40m"
    BG_RED = "\033[41m"
    BG_GREEN = "\033[42m"
    BG_YELLOW = "\033[43m"
    BG_BLUE = "\033[44m"


def _supports_color() -> bool:
    """Check if the terminal supports ANSI colors."""
    return hasattr(sys.stdout, "isatty") and sys.stdout.isatty()


def _c(text: str, *codes: str) -> str:
    """Wrap text with color codes if supported."""
    if not _supports_color():
        return text
    return "".join(codes) + text + Colors.RESET


# ─── Banner ───────────────────────────────────────────────────────────────────

BANNER = r"""
  ██╗  ██╗███╗   ██╗ ██████╗ ██╗  ██╗    ██████╗ ███████╗██╗   ██╗
  ██║ ██╔╝████╗  ██║██╔═══██╗╚██╗██╔╝    ██╔══██╗██╔════╝██║   ██║
  █████╔╝ ██╔██╗ ██║██║   ██║ ╚███╔╝     ██║  ██║█████╗  ██║   ██║
  ██╔═██╗ ██║╚██╗██║██║   ██║ ██╔██╗     ██║  ██║██╔══╝  ╚██╗ ██╔╝
  ██║  ██╗██║ ╚████║╚██████╔╝██╔╝ ██╗    ██████╔╝███████╗ ╚████╔╝
  ╚═╝  ╚═╝╚═╝  ╚═══╝ ╚═════╝ ╚═╝  ╚═╝    ╚═════╝ ╚══════╝  ╚═══╝
"""

TAGLINE = "  Production Grade Deployment Tool  |  Knox Infrastructure Suite"


def print_banner():
    """Print the styled Knox Dev banner."""
    print(_c(BANNER, Colors.BRIGHT_CYAN, Colors.BOLD))
    print(_c(f"  {'─' * 66}", Colors.BRIGHT_BLACK))
    print(_c(TAGLINE, Colors.BRIGHT_BLACK))
    print(_c(f"  {'─' * 66}", Colors.BRIGHT_BLACK))
    print()


# ─── Section Headers ──────────────────────────────────────────────────────────

def print_section(title: str, icon: str = "▶"):
    """Print a styled section header."""
    print()
    print(_c(f"  {icon}  {title}", Colors.BRIGHT_BLUE, Colors.BOLD))
    print(_c(f"  {'─' * 50}", Colors.BRIGHT_BLACK))


def print_step(message: str, step_num: Optional[int] = None, total: Optional[int] = None):
    """Print a step with optional step counter."""
    prefix = ""
    if step_num is not None and total is not None:
        counter = _c(f"[{step_num}/{total}]", Colors.BRIGHT_BLACK)
        prefix = f"{counter} "
    print(f"  {prefix}{_c('·', Colors.BRIGHT_BLUE)} {message}")


# ─── Status Messages ──────────────────────────────────────────────────────────

def print_success(message: str):
    """Print a success message."""
    icon = _c("✔", Colors.BRIGHT_GREEN, Colors.BOLD)
    print(f"  {icon}  {message}")


def print_error(message: str):
    """Print an error message."""
    icon = _c("✘", Colors.BRIGHT_RED, Colors.BOLD)
    print(f"  {icon}  {_c(message, Colors.BRIGHT_RED)}")


def print_warning(message: str):
    """Print a warning message."""
    icon = _c("⚠", Colors.BRIGHT_YELLOW, Colors.BOLD)
    print(f"  {icon}  {_c(message, Colors.BRIGHT_YELLOW)}")


def print_info(message: str):
    """Print an info message."""
    icon = _c("ℹ", Colors.BRIGHT_CYAN)
    print(f"  {icon}  {_c(message, Colors.DIM)}")


def print_cmd(command: str):
    """Print a command being executed."""
    print(f"  {_c('$', Colors.BRIGHT_MAGENTA)} {_c(command, Colors.BRIGHT_BLACK)}")


# ─── Summary Box ──────────────────────────────────────────────────────────────

def print_config_table(config: dict):
    """Print a configuration summary table."""
    width = 54
    print()
    print(_c(f"  ┌{'─' * width}┐", Colors.BRIGHT_BLACK))
    print(_c(f"  │{'  📋  DEPLOYMENT CONFIGURATION':^{width}}│", Colors.BRIGHT_BLACK))
    print(_c(f"  ├{'─' * width}┤", Colors.BRIGHT_BLACK))
    for key, value in config.items():
        key_str = _c(f"  {key:<22}", Colors.BRIGHT_CYAN)
        val_str = str(value)
        if len(val_str) > width - 26:
            val_str = val_str[:width - 29] + "..."
        line = f"{key_str}{val_str}"
        pad = width - 22 - len(str(value)[:width - 26])
        print(f"  │{key_str}{val_str}{' ' * max(0, pad)}│")
    print(_c(f"  └{'─' * width}┘", Colors.BRIGHT_BLACK))
    print()


def print_deployment_summary(project_name: str, build_dir: str, port: int, host: str):
    """Print final deployment summary box."""
    width = 56
    print()
    print(_c(f"  ╔{'═' * width}╗", Colors.BRIGHT_GREEN))
    print(_c(f"  ║{'  🚀  DEPLOYMENT SUCCESSFUL':^{width}}║", Colors.BRIGHT_GREEN, Colors.BOLD))
    print(_c(f"  ╠{'═' * width}╣", Colors.BRIGHT_GREEN))

    rows = [
        ("Project", project_name),
        ("Build Dir", build_dir),
        ("Listening", f"http://{host}:{port}"),
    ]
    for label, value in rows:
        row = f"  {label:<12}  {value}"
        padding = width - len(row)
        print(_c(f"  ║{row}{' ' * max(0, padding)}║", Colors.BRIGHT_GREEN))

    print(_c(f"  ╚{'═' * width}╝", Colors.BRIGHT_GREEN))
    print()


# ─── Interactive Prompts ───────────────────────────────────────────────────────

def prompt(message: str, default: Optional[str] = None) -> str:
    """Prompt user for input with optional default value."""
    default_hint = _c(f" [{default}]", Colors.BRIGHT_BLACK) if default else ""
    arrow = _c("  ❯ ", Colors.BRIGHT_CYAN, Colors.BOLD)
    try:
        value = input(f"{arrow}{message}{default_hint}: ").strip()
    except (KeyboardInterrupt, EOFError):
        print()
        print_warning("Deployment cancelled by user.")
        sys.exit(0)
    return value if value else (default or "")


def confirm(message: str, default: bool = True) -> bool:
    """Ask yes/no confirmation."""
    hint = _c("[Y/n]" if default else "[y/N]", Colors.BRIGHT_BLACK)
    arrow = _c("  ❯ ", Colors.BRIGHT_YELLOW, Colors.BOLD)
    try:
        raw = input(f"{arrow}{message} {hint}: ").strip().lower()
    except (KeyboardInterrupt, EOFError):
        print()
        print_warning("Deployment cancelled by user.")
        sys.exit(0)
    if not raw:
        return default
    return raw in ("y", "yes")


# ─── Spinner ──────────────────────────────────────────────────────────────────

class Spinner:
    """Simple non-blocking console spinner for long operations."""

    FRAMES = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]

    def __init__(self, message: str):
        self.message = message
        self._idx = 0
        self._active = False

    def tick(self):
        frame = _c(self.FRAMES[self._idx % len(self.FRAMES)], Colors.BRIGHT_CYAN)
        print(f"\r  {frame}  {self.message}", end="", flush=True)
        self._idx += 1
        time.sleep(0.1)

    def done(self, success: bool = True):
        icon = _c("✔", Colors.BRIGHT_GREEN) if success else _c("✘", Colors.BRIGHT_RED)
        print(f"\r  {icon}  {self.message}        ")
