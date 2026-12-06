"""La sentencia de expresión (y x++/x--)."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from compiler.syntax.t_types import TokenType
from ... import pratt
from ...context import ParserContext
from ...cursor import Cursor


#: '++' / '--' -> el operador binario que los expande.
_STEP_OPS = {TokenType.INCREMENT: "+", TokenType.DECREMENT: "-"}


def parse_expr_stmt(cursor: Cursor, ctx: ParserContext) -> ast.ExprStmt:
    tok = cursor.peek()
    expr = pratt.parse_expression(cursor, ctx)
    # 'x++;' / 'x--;' son sentencia, no expresión: así no hay que decidir si
    # valen el valor viejo o el nuevo
    paso = _STEP_OPS.get(cursor.peek().type)
    if paso is not None:
        op_tok = cursor.advance()
        from ...expressions.led import expandir_compuesta
        uno = ast.Literal(ln=op_tok.ln, col=op_tok.col, value=1,
                          literal_kind="int")
        expr = expandir_compuesta(op_tok, expr, uno, paso)
    cursor.expect(TokenType.SEMICOLON)
    return ast.ExprStmt(ln=tok.ln, col=tok.col, expr=expr)
