"""
Console UI utilities for CLI output.

This version is ASCII-safe to avoid UnicodeEncodeError on terminals using
legacy encodings (for example cp1252).
"""

import sys
import time
from typing import Optional


class Colors:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN = "\033[36m"
    BRIGHT_BLACK = "\033[90m"


def _supports_color() -> bool:
    return hasattr(sys.stdout, "isatty") and sys.stdout.isatty()


def _safe_text(text: str) -> str:
    enc = getattr(sys.stdout, "encoding", None) or "utf-8"
    try:
        text.encode(enc)
        return text
    except UnicodeEncodeError:
        return text.encode(enc, errors="replace").decode(enc, errors="replace")


def _emit(text: str, end: str = "\n", flush: bool = False):
    print(_safe_text(text), end=end, flush=flush)


def _c(text: str, *codes: str) -> str:
    if not _supports_color():
        return text
    return "".join(codes) + text + Colors.RESET


BANNER = r"""
  _  __                 ____             
 | |/ /_ __   _____  __|  _ \  _____   __
 | ' /| '_ \ / _ \ \/ /| | | |/ _ \ \ / /
 | . \| | | | (_) >  < | |_| |  __/\ V / 
 |_|\_\_| |_|\___/_/\_\|____/ \___| \_/  
"""

TAGLINE = "  Production Grade Deployment Tool | Knox Infrastructure Suite"


def print_banner():
    _emit(_c(BANNER, Colors.CYAN, Colors.BOLD))
    _emit(_c(f"  {'-' * 66}", Colors.BRIGHT_BLACK))
    _emit(_c(TAGLINE, Colors.BRIGHT_BLACK))
    _emit(_c(f"  {'-' * 66}", Colors.BRIGHT_BLACK))
    _emit("")


def print_section(title: str, icon: str = ">"):
    _emit("")
    _emit(_c(f"  {icon}  {title}", Colors.BLUE, Colors.BOLD))
    _emit(_c(f"  {'-' * 50}", Colors.BRIGHT_BLACK))


def print_step(message: str, step_num: Optional[int] = None, total: Optional[int] = None):
    prefix = ""
    if step_num is not None and total is not None:
        prefix = f"{_c(f'[{step_num}/{total}]', Colors.BRIGHT_BLACK)} "
    _emit(f"  {prefix}{_c('*', Colors.BLUE)} {message}")


def print_success(message: str):
    icon = _c("[OK]", Colors.GREEN, Colors.BOLD)
    _emit(f"  {icon}  {message}")


def print_error(message: str):
    icon = _c("[ERR]", Colors.RED, Colors.BOLD)
    _emit(f"  {icon}  {_c(message, Colors.RED)}")


def print_warning(message: str):
    icon = _c("[WARN]", Colors.YELLOW, Colors.BOLD)
    _emit(f"  {icon}  {_c(message, Colors.YELLOW)}")


def print_info(message: str):
    icon = _c("[INFO]", Colors.CYAN)
    _emit(f"  {icon}  {_c(message, Colors.DIM)}")


def print_cmd(command: str):
    _emit(f"  {_c('$', Colors.MAGENTA)} {_c(command, Colors.BRIGHT_BLACK)}")


def print_config_table(config: dict):
    width = 54
    _emit("")
    _emit(_c(f"  +{'-' * width}+", Colors.BRIGHT_BLACK))
    _emit(_c(f"  |{'  DEPLOYMENT CONFIGURATION':^{width}}|", Colors.BRIGHT_BLACK))
    _emit(_c(f"  +{'-' * width}+", Colors.BRIGHT_BLACK))
    for key, value in config.items():
        val_str = str(value)
        if len(val_str) > width - 26:
            val_str = val_str[:width - 29] + "..."
        pad = width - 22 - len(val_str[: width - 26])
        key_str = _c(f"  {key:<22}", Colors.CYAN)
        _emit(f"  |{key_str}{val_str}{' ' * max(0, pad)}|")
    _emit(_c(f"  +{'-' * width}+", Colors.BRIGHT_BLACK))
    _emit("")


def print_deployment_summary(project_name: str, build_dir: str, port: int, host: str):
    width = 56
    _emit("")
    _emit(_c(f"  +{'=' * width}+", Colors.GREEN))
    _emit(_c(f"  |{'  DEPLOYMENT SUCCESSFUL':^{width}}|", Colors.GREEN, Colors.BOLD))
    _emit(_c(f"  +{'=' * width}+", Colors.GREEN))
    rows = [
        ("Project", project_name),
        ("Build Dir", build_dir),
        ("Listening", f"http://{host}:{port}"),
    ]
    for label, value in rows:
        row = f"  {label:<12}  {value}"
        padding = width - len(row)
        _emit(_c(f"  |{row}{' ' * max(0, padding)}|", Colors.GREEN))
    _emit(_c(f"  +{'=' * width}+", Colors.GREEN))
    _emit("")


def prompt(message: str, default: Optional[str] = None) -> str:
    default_hint = _c(f" [{default}]", Colors.BRIGHT_BLACK) if default else ""
    arrow = _c("  > ", Colors.CYAN, Colors.BOLD)
    try:
        value = input(_safe_text(f"{arrow}{message}{default_hint}: ")).strip()
    except (KeyboardInterrupt, EOFError):
        _emit("")
        print_warning("Deployment cancelled by user.")
        sys.exit(0)
    return value if value else (default or "")


def confirm(message: str, default: bool = True) -> bool:
    hint = _c("[Y/n]" if default else "[y/N]", Colors.BRIGHT_BLACK)
    arrow = _c("  > ", Colors.YELLOW, Colors.BOLD)
    try:
        raw = input(_safe_text(f"{arrow}{message} {hint}: ")).strip().lower()
    except (KeyboardInterrupt, EOFError):
        _emit("")
        print_warning("Deployment cancelled by user.")
        sys.exit(0)
    if not raw:
        return default
    return raw in ("y", "yes")


class Spinner:
    FRAMES = ["-", "\\", "|", "/"]

    def __init__(self, message: str):
        self.message = message
        self._idx = 0

    def tick(self):
        frame = _c(self.FRAMES[self._idx % len(self.FRAMES)], Colors.CYAN)
        _emit(f"\r  {frame}  {self.message}", end="", flush=True)
        self._idx += 1
        time.sleep(0.1)

    def done(self, success: bool = True):
        icon = _c("[OK]", Colors.GREEN) if success else _c("[ERR]", Colors.RED)
        _emit(f"\r  {icon}  {self.message}        ")

