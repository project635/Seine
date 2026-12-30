"""Seine web GUI - a local browser front-end over the same Session the TUI uses.

Desktop-only (needs a browser); binds to localhost. Launched via `seine gui`.
"""
from .server import create_app, serve

__all__ = ["create_app", "serve"]
