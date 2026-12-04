"""Ligar un módulo a un nombre (const io = #import IO;)."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from compiler.syntax.t_types import TokenType
from ...context import ParserContext
from ...cursor import Cursor
from ..directives import parse_from_dir, parse_import_dir


def _looks_like_import_binding(cursor: Cursor) -> bool:
    return (
        cursor.peek().type is TokenType.IDENTIFIER
        and cursor.peek(1).type is TokenType.ASSIGN
        and cursor.peek(2).type is TokenType.DIRECTIVE
        and cursor.peek(2).value in ("import", "from")
    )


def _parse_import_binding(cursor: Cursor, ctx: ParserContext, start_tok, qualifier) -> ast.ImportBinding:
    name_tok = cursor.expect(TokenType.IDENTIFIER)
    cursor.expect(TokenType.ASSIGN)
    directive_name = cursor.peek().value
    source = parse_import_dir(cursor, ctx) if directive_name == "import" else parse_from_dir(cursor, ctx)
    return ast.ImportBinding(ln=start_tok.ln, col=start_tok.col, qualifier=qualifier,
                              name=name_tok.lexeme, source=source)


# Nombres que archivos anteriores de este paquete usan al ejecutar y que
# no podían importar al cargar sin formar un ciclo: se los da este archivo.
from . import var_decl as _var_decl_module  # noqa: E402
_var_decl_module._looks_like_import_binding = _looks_like_import_binding
_var_decl_module._parse_import_binding = _parse_import_binding
