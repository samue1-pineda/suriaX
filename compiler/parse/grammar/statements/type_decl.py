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
    """``[qualifier] "type" IDENTIFIER [ "=" expression ] ";"`` (EBNF).

    Declara un tipo nominal OPACO (ver ``ast_nodes.TypeDecl``). Se alcanza
    por dos vias: desde ``parse_var_decl`` cuando hay qualifier
    (``const type int8;``) y desde el dispatch cuando no lo hay
    (``type Blk;``); por eso ``start_tok``/``qualifier`` son opcionales.
    """
    if start_tok is None:
        start_tok = cursor.peek()
    cursor.expect(TokenType.TYPE)
    name_tok = cursor.expect_name()
    params, bounds = parse_type_params(cursor, ctx)

    value = None
    if cursor.match(TokenType.ASSIGN):
        # 'type' es de primera clase: el valor es una expresion que produce
        # un tipo (p. ej. una llamada a una 'fn ... -> type').
        value = pratt.parse_expression(cursor, ctx)

    cursor.expect(TokenType.SEMICOLON)
    return ast.TypeDecl(ln=start_tok.ln, col=start_tok.col,
                        qualifier=qualifier, name=name_tok.lexeme, value=value,
                        type_params=params, type_bounds=bounds)


# Nombres que archivos anteriores de este paquete usan al ejecutar y que
# no podían importar al cargar sin formar un ciclo: se los da este archivo.
from . import var_decl as _var_decl_module  # noqa: E402
_var_decl_module.parse_type_decl = parse_type_decl
