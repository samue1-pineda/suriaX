"""Los argumentos de una llamada."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from compiler.syntax.t_types import TokenType
from typing import List
from ...context import ParserContext
from ...cursor import Cursor
from .struct_literal import _struct_literals_allowed


def _parse_call_args(cursor: Cursor, ctx: ParserContext):
    """Los argumentos de una llamada y la explicacion de una lectura generica
    ambigua entre ellos (``""`` si no la hubo; ver _comparison_reading)."""
    outer = ctx.args_hint
    ctx.args_hint = ""
    try:
        args = _parse_arg_list(cursor, ctx)
        return args, ctx.args_hint
    finally:
        ctx.args_hint = outer


def _parse_arg_list(cursor: Cursor, ctx: ParserContext) -> List[ast.Expression]:
    """``arg_list = expression { "," expression }``."""
    args: List[ast.Expression] = []
    if cursor.check(TokenType.R_PAREN):
        return args
    from ... import pratt
    with _struct_literals_allowed(ctx, in_args=True):
        args.append(pratt.parse_expression(cursor, ctx))
        while cursor.match(TokenType.COMMA):
            args.append(pratt.parse_expression(cursor, ctx))
    return args
