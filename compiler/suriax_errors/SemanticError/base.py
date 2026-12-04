"""La clase base de los errores semánticos y el error de 'nodo sin handler'."""

from __future__ import annotations

from typing import Any, Optional
from ..error import CompilerError, Severity


class SemanticError(CompilerError):
    """Base para los errores de la fase semántica.

    Agrupa problemas de símbolos, mutabilidad, propiedad, hooks y llamadas.
    Los errores de tipo más específicos se representan con clases propias del
    AST o del subsistema de tipos para mantener el reporte más claro.
    """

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

    NO es un error del programa que se compila: es un defecto del compilador.
    Se reporta como diagnóstico —y no con una excepción— por la misma razón
    que el resto de la fase: un fallo no debe tirar la compilación entera ni
    esconder los diagnósticos reales que ya se habían acumulado. Va con
    severidad ``PANIC`` para que se distinga de un error del usuario.

    Existe porque el silencio costó caro: el despacho de ``scope_resolver``
    ignoraba sin decir nada las clases que no estaban en su tabla, y por eso
    el inicializador de un ``type_decl`` cruzó el frontend entero sin que
    nadie lo mirara.
    """
    severity = Severity.PANIC

    def __init__(self, message: Any = "nodo sin handler en esta pasada",
                 **kwargs: Any):
        super().__init__(message, code="SEM000", **kwargs)
