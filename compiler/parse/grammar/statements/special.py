"""Sentencias que empiezan por with, fn o '('."""

from __future__ import annotations

from compiler.errors import ParseError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.t_types import TokenType
from ...context import ParserContext
from ...cursor import Cursor
from .expr_stmt import parse_expr_stmt
from .lookahead import _TYPE_ONLY_STARTS, _parenthesized_type_ahead
from .var_decl import parse_var_decl


def _with(cursor: Cursor, ctx: ParserContext) -> ast.Statement:
    from ..with_stmt import parse_with_stmt  # import diferido: with -> block -> statements
    return parse_with_stmt(cursor, ctx)


def _fn_statement(cursor: Cursor, ctx: ParserContext) -> ast.Statement:
    """``fn(int) -> int g = doble;``: un TIPO funcion arranca la declaracion.

    Igual que ``int x = 3;`` se escribe sin ``var``, un binding de tipo
    funcion tambien. ``fn`` seguido de ``(`` solo puede ser un tipo (una
    declaracion de funcion lleva su nombre ahi); cualquier otra forma sigue
    el camino de siempre, con el diagnostico de siempre."""
    if cursor.peek(1).type is TokenType.L_PAREN:
        return parse_var_decl(cursor, ctx)
    return parse_expr_stmt(cursor, ctx)


def _paren_statement(cursor: Cursor, ctx: ParserContext) -> ast.Statement:
    """``(fn(int) -> int)? h = null;``: un tipo ENTRE PARENTESIS arranca la
    declaracion, igual que ``fn(int) -> int g = doble;`` sin ``var``.

    Se decide con dos tokens de lookahead y sin retroceso: tras el ``(``,
    ``fn (`` o una palabra de tipo (``int``, ``str``, ``error``...) no pueden
    empezar ninguna expresion, asi que el parentesis solo puede agrupar un
    tipo. Un nombre (``(Caja ptr)? p``) si podria empezar una expresion
    (``(c) = d;``): ese caso sigue el camino de las expresiones y, si como
    expresion no se entiende y tiene forma de tipo, el error pide ``var``.
    Antes la forma con ``fn`` era ``PAR012: token inesperado en expresion:
    FUNCTION``, que no decia que faltaba ``var``."""
    nxt = cursor.peek(1).type
    if (nxt is TokenType.FUNCTION and cursor.peek(2).type is TokenType.L_PAREN)             or nxt in _TYPE_ONLY_STARTS:
        return parse_var_decl(cursor, ctx)
    start = cursor.pos
    try:
        return parse_expr_stmt(cursor, ctx)
    except ParseError.ParseError as exc:
        if not _parenthesized_type_ahead(cursor, start):
            raise
        raise ParseError.ExpectedTokenError(
            f"{exc.message}. Si es una declaracion con un tipo entre "
            "parentesis, empiezala con 'var' o 'const' "
            "('var (Caja ptr)? p = null;'): sin ellos, un '(' al comienzo de "
            "una sentencia abre una expresion",
            line=exc.line, column=exc.column,
        ) from exc
