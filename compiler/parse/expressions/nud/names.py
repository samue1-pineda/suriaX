"""Nombres, '.campo' de un with y paréntesis de agrupación."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from compiler.syntax.t_types import TokenType
from ...context import ParserContext
from ...cursor import Cursor
from .struct_literal import _struct_literals_allowed


# ----------------------------------------------------------------------------
# handlers 'primary' individuales
# ----------------------------------------------------------------------------

def _receiver_member(cursor: Cursor, ctx: ParserContext) -> ast.Expression:
    from ...grammar.with_stmt import parse_receiver_member  # import diferido (ciclo)
    return parse_receiver_member(cursor, ctx)


def _identifier(cursor: Cursor, ctx: ParserContext) -> ast.Expression:
    tok = cursor.advance()
    return ast.Identifier(ln=tok.ln, col=tok.col, name=tok.lexeme)


def _grouping(cursor: Cursor, ctx: ParserContext) -> ast.Expression:
    """``"(" expression ")"`` -- no genera nodo propio, devuelve la interna."""
    cursor.expect(TokenType.L_PAREN)
    from ... import pratt
    with _struct_literals_allowed(ctx):
        expr = pratt.parse_expression(cursor, ctx)
    cursor.expect(TokenType.R_PAREN)
    return expr
