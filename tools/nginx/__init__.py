"""Nginx package public API."""

from tools.nginx.service import generate_nginx_config

__all__ = [
    "generate_nginx_config",
]
