"""Las dos sentencias del modelo de memoria.

::
    move_stmt = "move" expression ";"
    free_stmt = "free" expression ";"
"""

from __future__ import annotations

try:
    from compiler.syntax import ast_nodes as ast
    from compiler.syntax.t_types import TokenType
except ImportError:  # pragma: no cover - ejecucion directa
    from compiler.syntax import ast_nodes as ast  # type: ignore
    from t_types import TokenType  # type: ignore

from .. import pratt
from ..context import ParserContext
from ..cursor import Cursor


def parse_move_stmt(cursor: Cursor, ctx: ParserContext) -> ast.MoveStmt:
    """``"move" expression ";"`` -- transferencia de propiedad."""
    tok = cursor.expect(TokenType.MOVE)
    target = pratt.parse_expression(cursor, ctx)
    cursor.expect(TokenType.SEMICOLON)
    return ast.MoveStmt(ln=tok.ln, col=tok.col, target=target)


def parse_free_stmt(cursor: Cursor, ctx: ParserContext) -> ast.FreeStmt:
    """``"free" expression ";"`` -- destruccion anticipada."""
    tok = cursor.expect(TokenType.FREE)
    target = pratt.parse_expression(cursor, ctx)
    cursor.expect(TokenType.SEMICOLON)
    return ast.FreeStmt(ln=tok.ln, col=tok.col, target=target)


__all__ = ["parse_move_stmt", "parse_free_stmt"]
