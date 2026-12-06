"""Errores internos del compilador (``ICE000``): un fallo del compilador, no del programa.

Sale con su propio código de salida (``6``) y se muestra con la traza de la
excepción original; nunca se disfraza de error del programa. Ver
``docs/source/internals/driver.md``.
"""

from __future__ import annotations

import os
import traceback
from typing import Optional

from .error import CompilerError, Severity

#: raíz del repositorio, para hallar en la traza el último frame del compilador
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))


class InternalCompilerError(CompilerError):
    """El compilador falló por un error propio mientras procesaba un archivo.

    No es un error de tu programa: es un bug del compilador. Repórtalo con el
    archivo que se estaba compilando y la traza completa (``--debug`` la deja
    en ``dumps/``).
    """

    severity = Severity.PANIC

    def __init__(self, message: str = "error interno del compilador", *,
                 phase: Optional[str] = None, file: Optional[str] = None,
                 cause: Optional[BaseException] = None, **kwargs) -> None:
        # 'file' no se pasa como ubicación: daría una línea 1:1 falsa
        super().__init__(message, code="ICE000", phase=phase or "interno",
                         **kwargs)
        self.file = file
        self.cause = cause

    @classmethod
    def desde(cls, exc: BaseException, *, phase: str,
              file: Optional[str] = None) -> "InternalCompilerError":
        """Envuelve la excepción ``exc`` ocurrida en ``phase``; el mensaje
        nombra la excepción y el sitio del compilador donde ocurrió."""
        sitio = cls._sitio_en_el_compilador(exc)
        mensaje = (f"error interno del compilador en la fase '{phase}': "
                   f"{type(exc).__name__}: {exc}")
        if sitio:
            mensaje += f" [{sitio}]"
        ice = cls(mensaje, phase=phase, file=file, cause=exc)
        ice.__cause__ = exc
        return ice

    @staticmethod
    def _sitio_en_el_compilador(exc: BaseException) -> str:
        """``archivo:línea en función()`` del último frame del proyecto."""
        propios = [f for f in traceback.extract_tb(exc.__traceback__)
                   if os.path.abspath(f.filename).startswith(_REPO_ROOT)]
        if not propios:
            return ""
        ultimo = propios[-1]
        archivo = os.path.relpath(ultimo.filename, _REPO_ROOT).replace(os.sep, "/")
        return f"{archivo}:{ultimo.lineno} en {ultimo.name}()"

    def render(self) -> str:
        """El informe completo: la traza original y después el código, la
        fase y el archivo que se procesaba."""
        partes = []
        if self.cause is not None:
            partes.append("".join(traceback.format_exception(
                type(self.cause), self.cause, self.cause.__traceback__)).rstrip())
            partes.append("")
        partes.append(f"ICE000: error interno del compilador en la fase "
                      f"'{self.phase}'")
        if self.file:
            partes.append(f"  procesando: {self.file}")
        partes.append("  esto es un fallo del compilador, no de tu programa")
        return "\n".join(partes)


__all__ = ["InternalCompilerError"]
