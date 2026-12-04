"""Rutas relativas a la raíz del proyecto."""

from __future__ import annotations

import os
from typing import Optional


def project_root(config: Optional[dict]) -> str:
    """Raíz del proyecto según la config (fallback: CWD)."""
    if config:
        root = config.get("_root")
        if root:
            return root
    return os.getcwd()


def resolve_path(config: Optional[dict], path: str) -> str:
    """Resuelve ``path`` contra la raíz del proyecto si es relativo.

    Regla ÚNICA de resolución de rutas de la configuración: los absolutos
    pasan intactos; ``~`` se expande; lo relativo se ancla a
    :func:`project_root` — nunca al CWD del proceso.
    """
    path = os.path.expanduser(path)
    if os.path.isabs(path):
        return path
    return os.path.normpath(os.path.join(project_root(config), path))
