"""El literal de struct 'Tipo{ campo: valor }' y cuándo se admite."""

from __future__ import annotations

from contextlib import contextmanager
from compiler.syntax import ast_nodes as ast
from compiler.syntax.t_types import TokenType
from typing import List
from ...context import ParserContext
from ...cursor import Cursor


def _struct_literal(cursor: Cursor, ctx: ParserContext,
                    name_expr: ast.Expression, type_name: str,
                    type_args=None) -> ast.Expression:
    """``IDENTIFIER { "." IDENTIFIER } [ type_args ] "{" [ IDENTIFIER ":" expression { "," ... } ] "}"``; coma final tolerada."""
    cursor.expect(TokenType.L_BRACE)
    from ... import pratt
    names: List[str] = []
    values: List[ast.Expression] = []
    with _struct_literals_allowed(ctx):
        while not cursor.check(TokenType.R_BRACE) and not cursor.at_end():
            name_tok = cursor.expect_name()
            cursor.expect(TokenType.COLON)
            names.append(name_tok.lexeme)
            values.append(pratt.parse_expression(cursor, ctx))
            if not cursor.match(TokenType.COMMA):
                break
    cursor.expect(TokenType.R_BRACE)
    return ast.StructLiteral(ln=name_expr.ln, col=name_expr.col,
                             type_name=type_name, field_names=names,
                             values=values, type_args=type_args or [])


@contextmanager
def _struct_literals_allowed(ctx: ParserContext, in_args: bool = False):
    """Dentro de un delimitador vuelve a admitir literales de struct, aunque fuera estén suprimidos (``case f(Nodo{ v: 1 })``)."""
    previous = ctx.no_struct_literal
    previous_args = ctx.in_call_args
    ctx.no_struct_literal = False
    # tambien marca si este delimitador es la lista de argumentos de una
    # llamada (ver _comparison_reading): dentro de '(...)' o '[...]' no
    ctx.in_call_args = in_args
    try:
        yield
    finally:
        ctx.no_struct_literal = previous
        ctx.in_call_args = previous_args
