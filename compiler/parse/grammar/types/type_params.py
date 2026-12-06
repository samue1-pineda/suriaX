"""Parámetros de tipo con cotas (<T: Ord>) y argumentos de tipo (<int>)."""

from __future__ import annotations

from compiler.errors import ParseError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.t_types import TokenType
from ...context import ParserContext
from ...cursor import Cursor
from .names import _qualified_name


def parse_type_params(cursor: Cursor, ctx: ParserContext):
    """``type_params = [ "<" type_param { "," type_param } ">" ]``: los parámetros de un genérico, con cotas::

        type_param = IDENTIFIER [ ":" bound { "+" bound } ]
        bound      = NAME { "." NAME }

    Devuelve ``(nombres, cotas)``, con ``cotas`` solo para los que llevan
    alguna. Solo admite nombres: ``Vector<int>`` en una declaración se
    rechaza.
    """
    if not cursor.check(TokenType.LESS):
        return [], {}
    cursor.advance()
    params: list[str] = []
    bounds: dict = {}
    while True:
        name = _type_param(cursor)
        params.append(name)
        if cursor.match(TokenType.COLON):
            written = [_bound(cursor)]
            while cursor.match(TokenType.PLUS):
                written.append(_bound(cursor))
            # 'T: Ord + Ord' no es un error de sintaxis; lo dice la Semantica
            bounds[name] = written
        if not cursor.match(TokenType.COMMA):
            break
    cursor.expect(TokenType.GREATER)
    return params, bounds


def _bound(cursor: Cursor) -> ast.TypeBound:
    """``NAME { "." NAME }``: una cota, el nombre de un trait o de un concepto nativo (no un tipo)."""
    tok = cursor.peek()
    if tok.type is not TokenType.IDENTIFIER:
        raise ParseError.MissingTypeAnnotationError(
            f"una cota es el NOMBRE de un trait o de un concepto ('Eq', 'Ord', "
            f"'Hash', 'Print'), como en '<T: Ord + Hash>'; se encontro "
            f"'{tok.lexeme or tok.type.name}'",
            line=tok.ln, column=tok.col,
        )
    cursor.advance()
    return ast.TypeBound(ln=tok.ln, col=tok.col,
                         name=_qualified_name(cursor, tok.lexeme))


def _type_param(cursor: Cursor) -> str:
    tok = cursor.peek()
    if tok.type is not TokenType.IDENTIFIER:
        raise ParseError.MissingTypeAnnotationError(
            f"un parametro de tipo es un NOMBRE por ligar, no un tipo ya "
            f"escrito: '{tok.lexeme}' no sirve. Escribe 'Vector<T>' para "
            f"declarar el generico y 'Vector<int>' para usarlo",
            line=tok.ln, column=tok.col,
        )
    cursor.advance()
    return tok.lexeme


def parse_type_args(cursor: Cursor, ctx: ParserContext) -> list[ast.TypeExpr]:
    """``type_args = "<" type { "," type } ">"``; el llamador ya decidió que no es una comparación."""
    cursor.expect(TokenType.LESS)
    args = [_base_type.parse_type(cursor, ctx)]
    while cursor.match(TokenType.COMMA):
        args.append(_base_type.parse_type(cursor, ctx))
    cursor.expect(TokenType.GREATER)
    return args


from . import base_type as _base_type  # noqa: E402  (al final: el ciclo se cierra con el módulo ya completo)
