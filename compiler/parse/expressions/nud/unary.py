"""Operadores prefijos: not, -, ~, &."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from compiler.syntax.t_types import TokenType
from typing import Dict
from ...context import ParserContext
from ...cursor import Cursor


# '&' construye su propio nodo (AddrOf), no un UnaryOp
_UNARY_OPS: Dict[TokenType, str] = {
    TokenType.NOT: "not",
    TokenType.MINUS: "-",
    TokenType.TILDE: "~",
}


def parse_unary(cursor: Cursor, ctx: ParserContext) -> ast.Expression:
    tok = cursor.peek()
    if tok.type is TokenType.ADDRESS:
        cursor.advance()
        operand = parse_unary(cursor, ctx)
        return ast.AddrOf(ln=tok.ln, col=tok.col, operand=operand)
    operator = _UNARY_OPS.get(tok.type)
    if operator is not None:
        cursor.advance()
        operand = parse_unary(cursor, ctx)  # right-recursivo: '- - x' es valido
        # '-' pegado a un literal numérico da el literal negativo: es la única
        # forma de escribir el mínimo de 'int', cuyo opuesto no cabe
        if operator == "-" and isinstance(operand, ast.Literal) \
                and operand.literal_kind in ("int", "float"):
            return ast.Literal(ln=tok.ln, col=tok.col, value=-operand.value,
                               literal_kind=operand.literal_kind)
        return ast.UnaryOp(ln=tok.ln, col=tok.col, operator=operator, operand=operand)
    return _postfix.parse_postfix(cursor, ctx)


from . import postfix as _postfix  # noqa: E402  (al final: el ciclo se cierra con el módulo ya completo)
