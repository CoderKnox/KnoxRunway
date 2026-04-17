"""
UI state compatibility layer.

The canonical state manager now lives in core.state. This module keeps
legacy imports working.
"""

from core.state import StateManager, state_manager

__all__ = ["StateManager", "state_manager"]

