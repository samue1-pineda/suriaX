"""``function_decl`` y la firma de una lambda.

::
    function_decl = "fn" ( IDENTIFIER | DUNDER ) "(" [ param_list ] ")"
                    [ "->" type ] ( block | ";" )
    param_list     = param { "," param }
    param          = type IDENTIFIER

Sin ``->`` el retorno es un ``void`` sintético; con ``;`` en lugar del bloque
es un prototipo (``body`` en ``None``).
"""

from __future__ import annotations

from typing import List, Optional

try:
    from compiler.syntax import ast_nodes as ast
    from compiler.syntax.t_types import TokenType
    from compiler.errors import ParseError
except ImportError:  # pragma: no cover - ejecucion directa
    from compiler.syntax import ast_nodes as ast  # type: ignore
    from t_types import TokenType  # type: ignore
    import ParseError  # type: ignore

from ..context import ParserContext
from ..cursor import Cursor, is_reserved_word, reserved_word_error
from .block import parse_block
from .types import parse_type, parse_type_params


def parse_function_decl(cursor: Cursor, ctx: ParserContext,
                        visibility: Optional[str] = None,
                        specifier: Optional[str] = None) -> ast.FunctionDecl:
    """``[visibility] [hook|dunder] "fn" ( IDENTIFIER | DUNDER ) ...``, con el prefijo ya consumido.

    Con ``specifier`` el nombre debe ser ``__x__``; un ``fn __x__`` sin él es
    una función normal.
    """
    tok = cursor.expect(TokenType.FUNCTION)
    name_tok, dunder = _parse_function_name(cursor)
    if specifier is not None and dunder is None:
        raise ParseError.ExpectedTokenError(
            f"'{specifier}' requiere un nombre con forma '__x__'; "
            f"'{name_tok.lexeme}' no la tiene",
            line=name_tok.ln, column=name_tok.col,
        )
    # 'fn make<T>(...)': en una declaración '<' no puede ser una comparación
    type_params, type_bounds = parse_type_params(cursor, ctx)
    cursor.expect(TokenType.L_PAREN)
    params = _parse_param_list(cursor, ctx)
    cursor.expect(TokenType.R_PAREN)
    return_type = _parse_return_type(cursor, ctx, tok)
    body = _parse_body_or_prototype(cursor, ctx)
    return ast.FunctionDecl(ln=tok.ln, col=tok.col, name=name_tok.lexeme,
                             params=params, return_type=return_type, body=body,
                             dunder=dunder, specifier=specifier,
                             visibility=visibility, type_params=type_params,
                             type_bounds=type_bounds)


def _parse_return_type(cursor: Cursor, ctx: ParserContext, fn_tok) -> ast.TypeExpr:
    """``[ "->" type ]``; sin flecha, un ``void`` sintético ubicado en el ``fn``."""
    if cursor.match(TokenType.ARROW):
        return parse_type(cursor, ctx)
    return ast.PrimitiveTypeExpr(ln=fn_tok.ln, col=fn_tok.col, name="void")


def _parse_body_or_prototype(cursor: Cursor, ctx: ParserContext) -> Optional[ast.Block]:
    """``block | ";"`` -- el ``;`` declara un prototipo (cuerpo ``None``)."""
    if cursor.match(TokenType.SEMICOLON):
        return None
    return parse_block(cursor, ctx)  # 'parse_block' ya tolera un ';' final opcional


def parse_lambda_signature(cursor: Cursor, ctx: ParserContext, lambda_tok):
    """``"(" [ param_list ] ")" "->" type`` de una lambda: la flecha es obligatoria."""
    cursor.expect(TokenType.L_PAREN)
    params = _parse_param_list(cursor, ctx)
    cursor.expect(TokenType.R_PAREN)
    if not cursor.check(TokenType.ARROW):
        got = cursor.peek()
        raise ParseError.ExpectedTokenError(
            "una lambda escribe su tipo de retorno: 'lambda (...) -> R' "
            "('-> void' si no devuelve nada); se encontro "
            f"{got.type.name}",
            line=got.ln, column=got.col,
        )
    cursor.advance()
    return params, parse_type(cursor, ctx)


def _parse_function_name(cursor: Cursor):
    tok = cursor.peek()
    if tok.type is TokenType.DUNDER:
        cursor.advance()
        return tok, tok.value  # 'value' ya es el nombre sin guiones (ver scanners/ident.py)
    if tok.type is TokenType.IDENTIFIER:
        cursor.advance()
        return tok, None
    if is_reserved_word(tok):
        raise reserved_word_error(tok)
    raise ParseError.ExpectedTokenError(
        f"se esperaba el nombre de la funcion (IDENTIFIER o DUNDER), se encontro {tok.type.name}",
        line=tok.ln, column=tok.col,
    )


def _parse_param_list(cursor: Cursor, ctx: ParserContext) -> List[ast.Parameter]:
    params: List[ast.Parameter] = []
    if cursor.check(TokenType.R_PAREN):
        return params
    params.append(_parse_param(cursor, ctx))
    while cursor.match(TokenType.COMMA):
        params.append(_parse_param(cursor, ctx))
    return params


def _parse_param(cursor: Cursor, ctx: ParserContext) -> ast.Parameter:
    type_expr = parse_type(cursor, ctx)
    name_tok = cursor.expect_name()
    return ast.Parameter(ln=type_expr.ln, col=type_expr.col, type=type_expr, name=name_tok.lexeme)


__all__ = ["parse_function_decl", "parse_lambda_signature"]
