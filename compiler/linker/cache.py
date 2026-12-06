"""Caché de librerías por compilación (positiva y negativa) y guard de imports circulares.

Cada compilación de nivel superior empieza con :func:`nueva_compilacion`.
Una librería que falló se recuerda para reportar su error una sola vez.
"""

from __future__ import annotations

from typing import Dict, Optional, Set

from .library import LoadedLibrary

# ruta absoluta (archivo o carpeta de paquete) -> librería ya cargada.
_CACHE: Dict[str, LoadedLibrary] = {}
# rutas que ya fallaron: su diagnóstico ya se emitió, no se reintentan.
_FAILED: Set[str] = set()
# rutas actualmente en carga: si una reaparece, hay un ciclo de imports.
_LOADING: Set[str] = set()


def get(path: str) -> Optional[LoadedLibrary]:
    return _CACHE.get(path)


def put(path: str, library: LoadedLibrary) -> None:
    _CACHE[path] = library


def has_failed(path: str) -> bool:
    """¿Esta ruta ya falló? (su error ya está reportado)"""
    return path in _FAILED


def mark_failed(path: str) -> None:
    _FAILED.add(path)


def is_loading(path: str) -> bool:
    return path in _LOADING


def mark_loading(path: str) -> None:
    _LOADING.add(path)


def unmark_loading(path: str) -> None:
    _LOADING.discard(path)


def clear_cache() -> None:
    """Vacía la caché (positiva y negativa) y el guard de ciclos."""
    _CACHE.clear()
    _FAILED.clear()
    _LOADING.clear()


def nueva_compilacion() -> None:
    """Empieza una compilación: descarta lo cargado por la anterior (sus
    archivos pudieron cambiar y sus errores hay que volver a decirlos)."""
    clear_cache()


__all__ = [
    "get", "put", "has_failed", "mark_failed", "is_loading", "mark_loading",
    "unmark_loading", "clear_cache", "nueva_compilacion",
]
