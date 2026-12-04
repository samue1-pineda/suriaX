"""La tabla de sentencias y su punto de entrada."""

from __future__ import annotations

from compiler.errors import ParseError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.t_types import TokenType
from typing import Callable, Dict, Optional
from ...context import ParserContext
from ...cursor import Cursor
from ..control_flow import parse_break_stmt, parse_continue_stmt, parse_if_stmt, parse_match_stmt, parse_return_stmt, parse_while_stmt
from ..errors import parse_throw_stmt, parse_try_stmt
from ..memory import parse_free_stmt, parse_move_stmt
from ..testing import parse_expect_stmt
from .expr_stmt import parse_expr_stmt
from .import_binding import _looks_like_import_binding, _parse_import_binding
from .lookahead import _looks_like_typed_decl
from .misuse import _parse_mutable_misuse, _parse_ptr_prefix_misuse, _parse_specifier_misuse, _parse_visibility_misuse
from .special import _fn_statement, _paren_statement, _with
from .type_decl import parse_type_decl
from .var_decl import parse_var_decl


def parse_statement(cursor: Cursor, ctx: ParserContext,
                    visibility: Optional[str] = None) -> ast.Statement:
    """Despacha una sentencia. ``visibility`` solo lo pasa
    ``grammar/modifiers.py`` para un binding de NIVEL SUPERIOR
    (``public const int MAX = 10;``); se adjunta al nodo si es una declaracion
    que la admite (``VarDecl``/``TypeDecl``/``ImportBinding``) y es un error en
    cualquier otra forma. Dentro de un bloque siempre llega ``None`` (los
    tokens de visibilidad tienen su propio handler de mal uso)."""
    start = cursor.peek()
    node = _dispatch_statement(cursor, ctx)
    if visibility is not None:
        if isinstance(node, (ast.VarDecl, ast.TypeDecl, ast.ImportBinding)):
            node.visibility = visibility
        else:
            raise ParseError.InvalidStatementError(
                "la visibilidad (public/private/internal) solo aplica a "
                "declaraciones (fn, struct, enum o un binding)",
                line=start.ln, column=start.col,
            )
    return node


def _dispatch_statement(cursor: Cursor, ctx: ParserContext) -> ast.Statement:
    tok = cursor.peek()
    if tok.type is TokenType.IDENTIFIER or tok.type is TokenType.DUNDER:
        # Un tipo nominal puede llamarse '__x__' (ver Cursor.expect_name):
        # 'DUNDER' arranca la misma ambiguedad que 'IDENTIFIER' aqui.
        #
        # 'IDENTIFIER = #import/#from ...;' SIN qualifier (ver ast_nodes.ImportBinding):
        # debe probarse ANTES que 'parse_var_decl' porque ese solo se alcanza
        # via CONST/MUTABLE/tipo-keyword -- una forma sin qualifier nunca
        # llegaria ahi (bug encontrado en revision de calidad). Los alias de
        # import NO son parte del sistema de hooks, asi que este lookahead
        # sigue exigiendo IDENTIFIER (no DUNDER) para el nombre del alias.
        if _looks_like_import_binding(cursor):
            return _parse_import_binding(cursor, ctx, tok, qualifier=None)
        if _looks_like_typed_decl(cursor):
            return parse_var_decl(cursor, ctx)
        return parse_expr_stmt(cursor, ctx)

    handler = _STATEMENT_DISPATCH.get(tok.type)
    if handler is not None:
        return handler(cursor, ctx)
    return parse_expr_stmt(cursor, ctx)


_STATEMENT_DISPATCH: Dict[TokenType, Callable[[Cursor, ParserContext], ast.Statement]] = {
    TokenType.WITH: lambda c, x: _with(c, x),
    TokenType.CONST: parse_var_decl,
    TokenType.VAR: parse_var_decl,
    TokenType.TYPE: parse_type_decl,  # 'type X;' sin qualifier
    TokenType.MUTABLE: _parse_mutable_misuse,  # mal uso historico como qualifier
    TokenType.VOID: parse_var_decl,
    TokenType.BOOL: parse_var_decl,
    TokenType.INT: parse_var_decl,
    TokenType.FLOAT: parse_var_decl,
    TokenType.CHAR: parse_var_decl,
    TokenType.STR: parse_var_decl,
    TokenType.BYTE: parse_var_decl,
    TokenType.ERRORTYPE: parse_var_decl,  # 'error int n = ...;' (tipo union)
    TokenType.FUNCTION: _fn_statement,  # 'fn(int) -> int g = doble;'
    TokenType.L_PAREN: _paren_statement,  # '(fn(int) -> int)? h = null;'
    TokenType.THROW: parse_throw_stmt,
    TokenType.TRY: parse_try_stmt,
    TokenType.EXPECT: parse_expect_stmt,   # solo dentro de un 'test'
    TokenType.POINTER: _parse_ptr_prefix_misuse,  # 'ptr' ya no arranca un tipo (es postfijo)
    TokenType.IF: parse_if_stmt,
    TokenType.WHILE: parse_while_stmt,
    TokenType.MATCH: parse_match_stmt,
    TokenType.RETURN: parse_return_stmt,
    TokenType.BREAK: parse_break_stmt,
    TokenType.CONTINUE: parse_continue_stmt,
    TokenType.MOVE: parse_move_stmt,     # 'move expr;' o 'move region a -> region b;'
    TokenType.FREE: parse_free_stmt,
    # mal uso dentro de un bloque: visibilidad/especificador solo top-level
    TokenType.PUBLIC: _parse_visibility_misuse,
    TokenType.PRIVATE: _parse_visibility_misuse,
    TokenType.INTERNAL: _parse_visibility_misuse,
    TokenType.HOOK: _parse_specifier_misuse,
    TokenType.DUNDER_KW: _parse_specifier_misuse,
}
