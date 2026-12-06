"""La base y los errores generales de sintaxis."""

from __future__ import annotations

from typing import Any, Optional
from ..error import CompilerError


class ParseError(CompilerError):
    """Base de los errores del parser (fase ``parsing``)."""

    def __init__(
        self,
        message: Any,
        code: str = "PAR000",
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
            phase="parsing",
            loc=loc,
        )


class SyntaxError(ParseError):
    """Error general de sintaxis."""

    def __init__(self, message: Any = "error de sintaxis", **kwargs: Any):
        super().__init__(message, code="PAR001", **kwargs)


class UnexpectedTokenError(ParseError):
    """Se encontró un token que no corresponde al contexto esperado."""

    def __init__(self, message: Any = "token inesperado", **kwargs: Any):
        super().__init__(message, code="PAR002", **kwargs)


class ExpectedTokenError(ParseError):
    """Se esperaba un token concreto y se recibió otro."""

    def __init__(self, message: Any = "se esperaba un token", **kwargs: Any):
        super().__init__(message, code="PAR003", **kwargs)


class InvalidExpressionError(ParseError):
    """La expresión no encaja con la gramática esperada."""

    def __init__(self, message: Any = "expresión mal formada", **kwargs: Any):
        super().__init__(message, code="PAR012", **kwargs)


class InvalidStatementError(ParseError):
    """La sentencia no es válida en el contexto actual."""

    def __init__(self, message: Any = "sentencia inválida", **kwargs: Any):
        super().__init__(message, code="PAR013", **kwargs)


class UnexpectedEOFError(ParseError):
    """El archivo terminó antes de completar una construcción."""

    def __init__(self, message: Any = "fin de archivo inesperado", **kwargs: Any):
        super().__init__(message, code="PAR014", **kwargs)


class ExpressionTooDeepError(ParseError):
    """La construcción anida más de lo que el lenguaje admite.

    Una declaración admite hasta 500 niveles: bloques, llamadas y cadenas de
    operadores (``a + b + c`` es ``(a + b) + c``, un nivel por operador). Las
    pasadas son recursivas y el HIR guarda el árbol anidado. Qué hacer:
    repartir la expresión en variables intermedias o sacar bloques a
    funciones.
    """

    def __init__(self, message: Any = "expresión demasiado anidada", **kwargs: Any):
        super().__init__(message, code="PAR025", **kwargs)
