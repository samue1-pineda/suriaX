"""La declaración de variables."""

from __future__ import annotations

from compiler.errors import ParseError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.t_types import TokenType
from ... import pratt
from ...context import ParserContext
from ...cursor import Cursor
from ..types import parse_type
from .container_decl import _container_after_element, _container_declaration


def parse_var_decl(cursor: Cursor, ctx: ParserContext) -> ast.Statement:
    """``[qualifier] type IDENTIFIER [ "=" expression ] ";"``.

    ``const IO = #import IO;`` (``IDENTIFIER ASSIGN DIRECTIVE``) se detecta
    antes de leer un tipo y da un ``ImportBinding``.
    """
    start_tok = cursor.peek()
    qualifier = None
    if cursor.check(TokenType.CONST):
        qualifier = "const"
        cursor.advance()
    elif cursor.check(TokenType.VAR):
        qualifier = "var"
        cursor.advance()

    if _import_binding._looks_like_import_binding(cursor):
        return _import_binding._parse_import_binding(cursor, ctx, start_tok, qualifier)

    # 'const type int8;' declara un tipo, no una variable
    if cursor.check(TokenType.TYPE):
        return _type_decl.parse_type_decl(cursor, ctx, start_tok, qualifier)

    type_expr = parse_type(cursor, ctx)
    if isinstance(type_expr, ast.FunctionTypeExpr) and qualifier is None \
            and cursor.peek().type in (TokenType.L_BRACE, TokenType.SEMICOLON):
        # 'fn () -> int { ... }': falta el nombre de la función, no el de una
        # variable
        nxt = cursor.peek()
        raise ParseError.ExpectedTokenError(
            "a la declaracion de la funcion le falta el NOMBRE "
            "('fn nombre() -> ...'); 'fn(...)' sin nombre es un TIPO funcion",
            line=nxt.ln, column=nxt.col,
        )
    # 'const a = ...': lo leído como tipo era el nombre, y falta el tipo
    if cursor.check(TokenType.ASSIGN) and isinstance(
            type_expr, ast.NominalTypeExpr):
        raise ParseError.MissingTypeAnnotationError(
            f"falta el tipo de '{type_expr.name}': en suriaX un binding se "
            f"anota siempre. Escribe '{qualifier or 'var'} <tipo> "
            f"{type_expr.name} = ...' (no hay inferencia de tipos: el tipo de "
            "una variable se lee sin ejecutar el compilador en la cabeza)",
            line=type_expr.ln, column=type_expr.col,
        )
    # 'int vec.Vector val[8];': lo leído como tipo era el elemento
    contenedor = _container_after_element(cursor, ctx)
    name_tok = cursor.expect_name()

    capacidad = None
    if cursor.check(TokenType.L_BRACKET):
        cursor.advance()
        capacidad = pratt.parse_expression(cursor, ctx)
        cursor.expect(TokenType.R_BRACKET)

    value = None
    if cursor.match(TokenType.ASSIGN):
        value = pratt.parse_expression(cursor, ctx)

    cursor.expect(TokenType.SEMICOLON)

    if contenedor is not None or capacidad is not None:
        return _container_declaration(start_tok, qualifier, type_expr, contenedor,
                                    name_tok, capacidad, value)
    return ast.VarDecl(ln=start_tok.ln, col=start_tok.col, qualifier=qualifier,
                        type=type_expr, name=name_tok.lexeme, value=value)


from . import import_binding as _import_binding  # noqa: E402  (al final: el ciclo se cierra con el módulo ya completo)
from . import type_decl as _type_decl  # noqa: E402
