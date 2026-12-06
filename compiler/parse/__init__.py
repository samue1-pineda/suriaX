"""API pública del parser: ``parse(tokens)`` devuelve el AST y los errores recuperados."""

from __future__ import annotations

from typing import List, Tuple

try:
    from compiler.syntax import ast_nodes as ast
    from compiler.syntax.t_types import Token
except ImportError:  # pragma: no cover - ejecucion directa
    from compiler.syntax import ast_nodes as ast  # type: ignore
    from t_types import Token  # type: ignore

from .parser import Parser


def parse(tokens: List[Token]) -> Tuple[ast.Program, list]:
    """Analiza ``tokens`` y devuelve ``(programa, errores)``.

    ``errores`` son los ``ParseError`` recuperados en modo pánico; el
    programa es el mejor esfuerzo aun con errores.
    """
    parser = Parser(tokens)
    program = parser.parse()
    return program, parser.ctx.errors


__all__ = ["parse", "Parser"]
