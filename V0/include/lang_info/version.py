"""Versión del formato lang-info y del compilador."""

from __future__ import annotations



#: versión del esquema de esta salida (súbela si cambia la FORMA del JSON).
LANG_INFO_VERSION = 4


def _compiler_version() -> str:
    """Versión del compilador que produjo este JSON.

    La extensión y el LSP hablan con UN compilador concreto, y hasta ahora no
    tenían forma de saber cuál: si el usuario tiene un checkout viejo, el
    vocabulario que reciben es el viejo y el único síntoma es que algo no
    colorea. Publicarla convierte eso en un dato comprobable. Se LEE de
    ``version.py`` —la misma fuente que CMake y la documentación—, nunca se
    repite aquí.
    """
    try:
        from version import VERSION
    except ImportError:  # pragma: no cover - fuera del árbol del repositorio
        return "desconocida"
    return VERSION
