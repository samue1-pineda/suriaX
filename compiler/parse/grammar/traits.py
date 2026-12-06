"""``@trait``: la declaración de un contrato (``TraitDecl``), con gramática propia de prototipos.

::
    trait_struct = "@trait" [ visibility ] "struct" "{" { trait_method } "}" IDENTIFIER ";"
    trait_single = "@trait" [ visibility ] [ specifier ] "fn" DUNDER
                   "(" [ type_list ] ")" [ "->" type ] ";"
    trait_method = [ specifier ] "fn" ( IDENTIFIER | DUNDER )
                   "(" [ type_list ] ")" [ "->" type ] ";"
    type_list    = type [ IDENTIFIER ] { "," type [ IDENTIFIER ] }

El nombre de un parámetro es opcional y se descarta: el contrato es la firma
de tipos.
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
from ..cursor import Cursor
from .prefixes import consume_specifier
from .types import parse_type


def parse_trait_decl(cursor: Cursor, ctx: ParserContext, deco_tok,
                     visibility: Optional[str]) -> ast.TraitDecl:
    """Analiza un ``@trait`` ya consumido (con su visibilidad), en forma struct o suelta."""
    if cursor.check(TokenType.STRUCT):
        return _parse_trait_struct(cursor, ctx, deco_tok, visibility)
    return _parse_trait_single(cursor, ctx, deco_tok, visibility)


def _parse_trait_struct(cursor: Cursor, ctx: ParserContext, deco_tok,
                        visibility: Optional[str]) -> ast.TraitDecl:
    cursor.expect(TokenType.STRUCT)
    cursor.expect(TokenType.L_BRACE)
    methods: List[ast.TraitMethod] = []
    while not cursor.check(TokenType.R_BRACE) and not cursor.at_end():
        methods.append(_parse_trait_method(cursor, ctx))
    cursor.expect(TokenType.R_BRACE)
    name_tok = cursor.expect_name()
    cursor.expect(TokenType.SEMICOLON)
    return ast.TraitDecl(ln=deco_tok.ln, col=deco_tok.col, name=name_tok.lexeme,
                         methods=methods, visibility=visibility)


def _parse_trait_single(cursor: Cursor, ctx: ParserContext, deco_tok,
                        visibility: Optional[str]) -> ast.TraitDecl:
    """Forma suelta: el trait es UN método y su nombre ES el del método."""
    method = _parse_trait_method(cursor, ctx)
    return ast.TraitDecl(ln=deco_tok.ln, col=deco_tok.col, name=method.name,
                         methods=[method], visibility=visibility)


def _parse_trait_method(cursor: Cursor, ctx: ParserContext) -> ast.TraitMethod:
    """``[ specifier ] "fn" NAME "(" [type_list] ")" [ "->" type ] ";"``; el especificador se tolera y no cambia nada."""
    consume_specifier(cursor)  # 'dunder'/'hook' opcional y sin efecto aquí
    tok = cursor.expect(TokenType.FUNCTION)
    name_tok = cursor.expect_name()
    cursor.expect(TokenType.L_PAREN)
    params = _parse_type_list(cursor, ctx)
    cursor.expect(TokenType.R_PAREN)
    return_type = None
    if cursor.match(TokenType.ARROW):
        return_type = parse_type(cursor, ctx)
    cursor.expect(TokenType.SEMICOLON)
    return ast.TraitMethod(ln=tok.ln, col=tok.col, name=name_tok.lexeme,
                           params=params, return_type=return_type)


def _parse_type_list(cursor: Cursor, ctx: ParserContext) -> List[ast.TypeExpr]:
    """Parámetros de un prototipo: tipos separados por coma, cada uno con un nombre opcional que se descarta."""
    params: List[ast.TypeExpr] = []
    if cursor.check(TokenType.R_PAREN):
        return params
    params.append(_trait_param(cursor, ctx))
    while cursor.match(TokenType.COMMA):
        params.append(_trait_param(cursor, ctx))
    return params


def _trait_param(cursor: Cursor, ctx: ParserContext) -> ast.TypeExpr:
    """``type [ IDENTIFIER ]``: tras un tipo completo, un nombre solo puede ser el del parámetro."""
    t = parse_type(cursor, ctx)
    cursor.match(TokenType.IDENTIFIER)
    return t


__all__ = ["parse_trait_decl"]
