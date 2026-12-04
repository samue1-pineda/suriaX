"""Operadores prefijos: not, -, ~, &."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from compiler.syntax.t_types import TokenType
from typing import Dict
from ...context import ParserContext
from ...cursor import Cursor


# --- prefijos unarios: 'unary = ( "not" | "-" | "&" ) unary | placement' ---
# '&' construye su nodo propio (AddrOf): las reglas de punteros (lvalue,
# mutabilidad heredada) son semantica de ese nodo, no de un operador generico.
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
        # '-' PEGADO a un literal numerico produce el literal NEGATIVO, no una
        # negacion de uno positivo. No es una optimizacion: es la unica forma
        # de escribir el minimo de 'int'. El rango de un entero con signo no
        # es simetrico —el minimo (-2^63) existe pero su opuesto (+2^63) NO—,
        # asi que leerlo como "menos el literal 9223372036854775808" obliga a
        # pasar por un valor que el tipo no puede representar.
        if operator == "-" and isinstance(operand, ast.Literal) \
                and operand.literal_kind in ("int", "float"):
            return ast.Literal(ln=tok.ln, col=tok.col, value=-operand.value,
                               literal_kind=operand.literal_kind)
        return ast.UnaryOp(ln=tok.ln, col=tok.col, operator=operator, operand=operand)
    return parse_postfix(cursor, ctx)
