"""La declaración de tipos (const type T;)."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from compiler.syntax.t_types import TokenType
from ... import pratt
from ...context import ParserContext
from ...cursor import Cursor
from ..types import parse_type_params


def parse_type_decl(cursor: Cursor, ctx: ParserContext, start_tok=None,
                    qualifier=None) -> ast.TypeDecl:
    """``[qualifier] "type" IDENTIFIER [ "=" expression ] ";"``: un tipo nominal opaco.

    ``start_tok``/``qualifier`` llegan desde ``parse_var_decl`` si hubo
    qualifier; sin él, desde el despacho.
    """
    if start_tok is None:
        start_tok = cursor.peek()
    cursor.expect(TokenType.TYPE)
    name_tok = cursor.expect_name()
    params, bounds = parse_type_params(cursor, ctx)

    value = None
    if cursor.match(TokenType.ASSIGN):
        # el valor es una expresión que produce un tipo ('fn ... -> type')
        value = pratt.parse_expression(cursor, ctx)

    cursor.expect(TokenType.SEMICOLON)
    return ast.TypeDecl(ln=start_tok.ln, col=start_tok.col,
                        qualifier=qualifier, name=name_tok.lexeme, value=value,
                        type_params=params, type_bounds=bounds)


# nombres que otros archivos del paquete usan al ejecutar y no pueden importar
# al cargar sin formar un ciclo
from . import var_decl as _var_decl_module  # noqa: E402
_var_decl_module.parse_type_decl = parse_type_decl
