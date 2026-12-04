"""La tabla de primarias y su punto de entrada."""

from __future__ import annotations

from compiler.errors import ParseError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.t_types import TokenType
from typing import Callable, Dict
from ...context import ParserContext
from ...cursor import Cursor
from .keywords import _cast, _move, _sizeof
from .lambda_expr import _lambda
from .literals import _lit_char, _lit_false, _lit_float, _lit_int, _lit_null, _lit_string, _lit_true
from .names import _grouping, _identifier, _receiver_member


def parse_primary(cursor: Cursor, ctx: ParserContext) -> ast.Expression:
    tok = cursor.peek()
    handler = PRIMARY_HANDLERS.get(tok.type)
    if handler is None:
        raise ParseError.InvalidExpressionError(
            f"token inesperado en expresion: {tok.type.name}",
            line=tok.ln, column=tok.col,
        )
    return handler(cursor, ctx)


PRIMARY_HANDLERS: Dict[TokenType, Callable[[Cursor, ParserContext], ast.Expression]] = {
    TokenType.IDENTIFIER: _identifier,
    TokenType.DOT: lambda c, x: _receiver_member(c, x),   # '.campo' de un 'with'
    TokenType.DUNDER: _identifier,  # referencia a un nombre '__x__' (p. ej. llamar un hook explicitamente)
    TokenType.INT_LIT: _lit_int,
    TokenType.FLOAT_LIT: _lit_float,
    TokenType.CHAR_LIT: _lit_char,
    TokenType.STRING_LIT: _lit_string,
    TokenType.TRUE: _lit_true,
    TokenType.FALSE: _lit_false,
    TokenType.NULL: _lit_null,
    TokenType.L_PAREN: _grouping,
    TokenType.SIZEOF: _sizeof,
    TokenType.CAST: _cast,
    TokenType.MOVE: _move,
    TokenType.LAMBDA: _lambda,
    # 'make' vuelve a ser un IDENTIFIER corriente.
}


# Nombres que archivos anteriores de este paquete usan al ejecutar y que
# no podían importar al cargar sin formar un ciclo: se los da este archivo.
from . import postfix as _postfix_module  # noqa: E402
_postfix_module.parse_primary = parse_primary
