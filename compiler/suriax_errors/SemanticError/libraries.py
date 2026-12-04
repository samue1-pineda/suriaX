"""Librerías: no encontrada, inválida, miembro que no exporta."""

from __future__ import annotations

from typing import Any
from .base import SemanticError


class LibraryNotFoundError(SemanticError):
    """No se encontró el archivo ``<lib>.libsrx`` en ninguna ruta de
    búsqueda (directorio del fuente + ``libraries.libsrx_paths`` de la
    configuración)."""

    def __init__(self, message: Any = "librería .libsrx no encontrada", **kwargs: Any):
        super().__init__(message, code="SEM009", **kwargs)


class InvalidLibraryError(SemanticError):
    """La librería ``.libsrx`` existe pero es inválida: no termina en
    ``#export <alias>``, su alias no coincide con el nombre importado, o su
    contenido tiene errores léxicos/sintácticos."""

    def __init__(self, message: Any = "librería .libsrx inválida", **kwargs: Any):
        super().__init__(message, code="SEM010", **kwargs)


class UnknownLibraryMemberError(SemanticError):
    """Se accede a un miembro (``IO.foo``) que la librería importada no
    exporta."""

    def __init__(self, message: Any = "miembro no exportado por la librería", **kwargs: Any):
        super().__init__(message, code="SEM011", **kwargs)
