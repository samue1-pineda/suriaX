"""El tipo función fn(A) -> R."""

from __future__ import annotations

from compiler.errors import ParseError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.t_types import TokenType
from ...context import ParserContext
from ...cursor import Cursor


def _parse_function_type(cursor: Cursor, ctx: ParserContext) -> ast.TypeExpr:
    """``"fn" "(" [ type { "," type } ] ")" [ "->" type ]``: un tipo función.

    Sin flecha el retorno es ``void``; tras ella va un ``type`` completo, con
    sus sufijos.
    """
    tok = cursor.advance()  # 'fn'
    if not cursor.check(TokenType.L_PAREN):
        nxt = cursor.peek()
        raise ParseError.MissingTypeAnnotationError(
            "un tipo funcion se escribe 'fn(<parametros>) -> <retorno>' "
            f"(p. ej. 'fn(int, str) -> bool'); tras 'fn' se encontro "
            f"{nxt.type.name}",
            line=nxt.ln, column=nxt.col,
        )
    cursor.advance()  # '('
    params = []
    if not cursor.check(TokenType.R_PAREN):
        params.append(_param_type(cursor, ctx))
        while cursor.match(TokenType.COMMA):
            params.append(_param_type(cursor, ctx))
    cursor.expect(TokenType.R_PAREN)
    if cursor.match(TokenType.ARROW):
        ret = _base_type.parse_type(cursor, ctx)
    else:
        ret = ast.PrimitiveTypeExpr(ln=tok.ln, col=tok.col, name="void")
    return ast.FunctionTypeExpr(ln=tok.ln, col=tok.col, params=params, ret=ret)


def _param_type(cursor: Cursor, ctx: ParserContext) -> ast.TypeExpr:
    """Un parámetro de un tipo función: solo su tipo; un nombre detrás es una declaración sin nombre, y se dice así."""
    t = _base_type.parse_type(cursor, ctx)
    nxt = cursor.peek()
    if nxt.type is TokenType.IDENTIFIER:
        raise ParseError.ExpectedTokenError(
            "a la declaracion de la funcion le falta el NOMBRE "
            "('fn nombre(int x) -> ...'); 'fn(' sin nombre es un TIPO "
            "funcion, y sus parametros solo llevan tipos ('fn(int) -> int')",
            line=nxt.ln, column=nxt.col,
        )
    return t


from . import base_type as _base_type  # noqa: E402  (al final: el ciclo se cierra con el módulo ya completo)
