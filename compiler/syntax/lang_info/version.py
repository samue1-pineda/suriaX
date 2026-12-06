"""Versión del formato lang-info y del compilador."""

from __future__ import annotations



#: versión del esquema de esta salida (súbela si cambia la FORMA del JSON).
LANG_INFO_VERSION = 4


def _compiler_version() -> str:
    """Versión del compilador que produjo este JSON, leída de ``version.py``."""
    try:
        from version import VERSION
    except ImportError:  # pragma: no cover - fuera del árbol del repositorio
        return "desconocida"
    return VERSION
