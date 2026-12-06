"""La clase base de los errores semánticos y el error de 'nodo sin handler'."""

from __future__ import annotations

from typing import Any, Optional
from ..error import CompilerError, Severity


class SemanticError(CompilerError):
    """Base de los errores de la Semántica (fase ``semantic``)."""

    def __init__(
        self,
        message: Any,
        code: str = "SEM000",
        line: Optional[int] = None,
        column: Optional[int] = None,
        file: Optional[str] = None,
        loc: Any = None,
    ):
        super().__init__(
            message,
            code=code,
            line=line,
            column=column,
            file=file,
            phase="semantic",
            loc=loc,
        )


class MissingHandlerError(SemanticError):
    """Un nodo del AST llegó a una pasada que no sabe recorrerlo.

    Es un defecto del compilador, no del programa. Se reporta como
    diagnóstico ``PANIC`` (no como excepción) para no esconder los
    diagnósticos ya acumulados; existe para que una pasada no ignore en
    silencio una clase que no está en su tabla.
    """
    severity = Severity.PANIC

    def __init__(self, message: Any = "nodo sin handler en esta pasada",
                 **kwargs: Any):
        super().__init__(message, code="SEM000", **kwargs)
