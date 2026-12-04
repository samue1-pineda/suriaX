"""Primarias con palabra reservada: sizeof, move, cast."""

from __future__ import annotations

from compiler.errors import ParseError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.t_types import TokenType
from ...context import ParserContext
from ...cursor import Cursor
from .unary import parse_unary


def _sizeof(cursor: Cursor, ctx: ParserContext) -> ast.Expression:
    tok = cursor.expect(TokenType.SIZEOF)
    cursor.expect(TokenType.L_PAREN)
    from ...grammar.types import parse_type
    type_expr = parse_type(cursor, ctx)
    cursor.expect(TokenType.R_PAREN)
    return ast.SizeofExpr(ln=tok.ln, col=tok.col, type=type_expr)


def _move(cursor: Cursor, ctx: ParserContext) -> ast.Expression:
    """``"move" expression`` en posicion de expresion.

    La forma de SENTENCIA (``move x;``) la parsea 'grammar/memory.py', que
    mira el token antes de llegar aqui: las dos conviven porque significan
    cosas distintas — la sentencia invalida, la expresion ademas entrega el
    valor a quien la escribio.
    """
    tok = cursor.expect(TokenType.MOVE)
    operand = parse_unary(cursor, ctx)
    return ast.MoveExpr(ln=tok.ln, col=tok.col, operand=operand)


def _cast(cursor: Cursor, ctx: ParserContext) -> ast.Expression:
    """``"cast" type_args "(" expression ")"`` -- exactamente UN argumento de
    tipo (``cast<int8>(x)``); la posicion ``<...>`` es la regla compartida
    ``grammar/types.parse_type_args`` (los genericos de libreria la reusaran)."""
    tok = cursor.expect(TokenType.CAST)
    from ...grammar.types import parse_type_args
    type_args = parse_type_args(cursor, ctx)
    if len(type_args) != 1:
        raise ParseError.InvalidExpressionError(
            f"'cast' toma exactamente un argumento de tipo, recibe {len(type_args)}",
            line=tok.ln, column=tok.col,
        )
    cursor.expect(TokenType.L_PAREN)
    from ... import pratt
    value = pratt.parse_expression(cursor, ctx)
    cursor.expect(TokenType.R_PAREN)
    return ast.CastExpr(ln=tok.ln, col=tok.col, type=type_args[0], value=value)
