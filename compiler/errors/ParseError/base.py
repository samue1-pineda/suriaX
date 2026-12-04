"""La base y los errores generales de sintaxis."""

from __future__ import annotations

from typing import Any, Optional
from ..error import CompilerError


class ParseError(CompilerError):
    """Base para los errores del parser.

    Se usa cuando el flujo de tokens no encaja con la gramática del lenguaje o
    cuando una construcción sintáctica no puede cerrarse correctamente.
    """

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

    Una declaración puede anidar hasta 500 niveles en su árbol: bloques
    dentro de bloques, llamadas dentro de llamadas y también las cadenas de
    operadores, que no anidan al escribirse pero sí al analizarse (``a + b +
    c`` es ``(a + b) + c``: un nivel por operador). El límite existe porque
    el árbol lo recorren pasadas recursivas y el HIR lo guarda anidado; sin
    él, una expresión muy larga acababa en un fallo interno más adelante.

    Qué hacer: reparte la expresión en variables intermedias o saca los
    bloques interiores a funciones. Los paréntesis no cuentan como niveles,
    pero miles de ellos anidados agotan al propio parser y dan este mismo
    diagnóstico.
    """

    def __init__(self, message: Any = "expresión demasiado anidada", **kwargs: Any):
        super().__init__(message, code="PAR025", **kwargs)
