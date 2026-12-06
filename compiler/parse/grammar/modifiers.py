"""Despacho de un item de nivel superior y de su prefijo de modificadores.

::
    top_level = [ "@" deco [args] ] [ visibility ] [ hook | dunder ] declaration
    visibility = "public" | "private" | "internal"        (sin token = publico)

Las directivas y ``test`` no llevan prefijo.
"""

from __future__ import annotations

try:
    from compiler.syntax import ast_nodes as ast
    from compiler.syntax.t_types import TokenType
    from compiler.errors import ParseError
except ImportError:  # pragma: no cover - ejecucion directa
    from compiler.syntax import ast_nodes as ast  # type: ignore
    from t_types import TokenType  # type: ignore
    import ParseError  # type: ignore

from ..context import ParserContext
from ..cursor import Cursor
from .block import parse_block
from .decorators import parse_decorator_decl
from .directives import parse_directive
from .enums import parse_enum_decl
from .functions import parse_function_decl
from .prefixes import consume_specifier, consume_visibility
from .statements import parse_statement
from .structs import parse_struct_decl


def parse_top_level_item(cursor: Cursor, ctx: ParserContext) -> ast.ASTNode:
    tok = cursor.peek()
    # directivas y 'test' no admiten prefijo de modificadores.
    if tok.type is TokenType.DIRECTIVE:
        return parse_directive(cursor, ctx)
    if tok.type is TokenType.TEST:
        return _parse_test_decl(cursor, ctx)
    # el decorador va primero y es dueño de su prefijo: '@impl(x) public struct ...'
    if tok.type is TokenType.DECORATOR:
        return parse_decorator_decl(cursor, ctx)

    visibility = consume_visibility(cursor)

    specifier = consume_specifier(cursor)
    if specifier is not None:
        if not cursor.check(TokenType.FUNCTION):
            nxt = cursor.peek()
            raise ParseError.ExpectedTokenError(
                f"'{specifier}' solo puede preceder a 'fn', se encontro "
                f"{nxt.type.name}",
                line=nxt.ln, column=nxt.col,
            )
        return parse_function_decl(cursor, ctx, visibility=visibility,
                                   specifier=specifier)

    tok = cursor.peek()
    # 'fn (' es un tipo función que abre un binding global
    # ('fn(int) -> int g = doble;'); una declaración lleva ahí el nombre
    if tok.type is TokenType.FUNCTION \
            and cursor.peek(1).type is not TokenType.L_PAREN:
        return parse_function_decl(cursor, ctx, visibility=visibility)
    if tok.type is TokenType.STRUCT:
        return parse_struct_decl(cursor, ctx, visibility=visibility)
    if tok.type is TokenType.ENUM:
        return parse_enum_decl(cursor, ctx, visibility=visibility)
    # binding top-level (const/var/type/tipo-keyword/IDENTIFIER=#import) o
    # cualquier otra sentencia; 'parse_statement' adjunta la visibilidad si
    # recae sobre un binding que la admite y la rechaza en otro caso.
    return parse_statement(cursor, ctx, visibility=visibility)


def _parse_test_decl(cursor: Cursor, ctx: ParserContext) -> ast.TestDecl:
    """Una prueba con nombre: ver ``grammar/testing.py``."""
    from .testing import parse_test_decl  # diferido: testing -> block -> statements
    return parse_test_decl(cursor, ctx)


__all__ = ["parse_top_level_item"]
