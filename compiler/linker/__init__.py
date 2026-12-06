"""Linker de las librerías ``.libsrx``: resuelve ``#import``/``#from`` entre unidades del lenguaje.

Liga los símbolos exportados y detecta imports circulares; no es el linker
de objetos del backend. Un módulo se llama como el alias de su ``#export``.
No importa ``compiler.config``: la configuración le llega ya cargada. Diseño
en ``docs/source/internals/linker.md``.
"""

from __future__ import annotations

from .cache import clear_cache, nueva_compilacion
from .library import LoadedLibrary
from .loader import NOTE_SRCX_AS_LIB
from .loading import load_library
from .resolver import find_library, search_paths

__all__ = [
    "LoadedLibrary", "load_library", "clear_cache", "nueva_compilacion", "search_paths",
    "find_library", "NOTE_SRCX_AS_LIB",
]

