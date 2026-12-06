"""Los tipos base y sus sufijos (ptr, mutable, ?)."""

from __future__ import annotations

from compiler.errors import ParseError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.t_types import TokenType
from typing import Dict
from ...context import ParserContext
from ...cursor import Cursor
from .function_type import _parse_function_type
from .names import _qualified_name
from .type_params import parse_type_args


_PRIMITIVE_TOKENS: Dict[TokenType, str] = {
    TokenType.VOID: "void",
    TokenType.BOOL: "bool",
    TokenType.INT: "int",
    TokenType.FLOAT: "float",
    TokenType.CHAR: "char",
    TokenType.STR: "str",
    TokenType.BYTE: "byte",
}


def parse_type(cursor: Cursor, ctx: ParserContext) -> ast.TypeExpr:
    base = _parse_base_type(cursor, ctx)
    # sufijos en el orden escrito: 'char? ptr' != 'char ptr?'
    while True:
        tok = cursor.peek()
        if tok.type is TokenType.NULLABLE:
            cursor.advance()
            base = ast.NullableTypeExpr(ln=tok.ln, col=tok.col, inner=base)
        elif tok.type is TokenType.POINTER:
            cursor.advance()
            is_mutable = cursor.match(TokenType.MUTABLE)  # 'T ptr mutable'
            base = ast.PointerTypeExpr(ln=tok.ln, col=tok.col, inner=base,
                                        mutable=is_mutable)
        else:
            return base


def _parse_base_type(cursor: Cursor, ctx: ParserContext) -> ast.TypeExpr:
    tok = cursor.peek()

    name = _PRIMITIVE_TOKENS.get(tok.type)
    if name is not None:
        cursor.advance()
        return ast.PrimitiveTypeExpr(ln=tok.ln, col=tok.col, name=name)

    if tok.type is TokenType.ERRORTYPE:
        # 'error T' o 'error' a secas, si lo que sigue no arranca un tipo
        cursor.advance()
        inner = _parse_error_inner(cursor, ctx)
        return ast.ErrorTypeExpr(ln=tok.ln, col=tok.col, inner=inner)

    if tok.type is TokenType.TYPE:
        # el metatipo: 'fn f() -> type'
        cursor.advance()
        return ast.MetaTypeExpr(ln=tok.ln, col=tok.col)

    if tok.type is TokenType.FUNCTION:
        return _parse_function_type(cursor, ctx)

    if tok.type is TokenType.L_PAREN:
        # tipo entre paréntesis, para '(fn(int) -> int)?'; los sufijos de
        # fuera los aplica 'parse_type'
        cursor.advance()
        inner = parse_type(cursor, ctx)
        cursor.expect(TokenType.R_PAREN)
        return inner

    if tok.type is TokenType.IDENTIFIER and tok.lexeme == "self":
        # 'self' en posición de tipo es el placeholder de trait; no es keyword
        # y no se cualifica
        cursor.advance()
        return ast.SelfTypeExpr(ln=tok.ln, col=tok.col)

    if tok.type is TokenType.IDENTIFIER or tok.type is TokenType.DUNDER:
        # un nominal llamado '__x__' también se referencia como tipo
        cursor.advance()
        name = _qualified_name(cursor, tok.lexeme)
        # argumentos de tipo ('Vector<int>'): en posición de tipo '<' no es
        # una comparación
        args = parse_type_args(cursor, ctx) if cursor.check(TokenType.LESS) else []
        return ast.NominalTypeExpr(ln=tok.ln, col=tok.col, name=name, args=args)

    if tok.type is TokenType.POINTER:
        # la forma prefija ('ptr char') se reporta con la forma postfija
        raise ParseError.MissingTypeAnnotationError(
            "'ptr' es un sufijo postfijo: escribe 'T ptr' en vez de 'ptr T' "
            "(p. ej. 'char ptr text', no 'ptr char text')",
            line=tok.ln, column=tok.col,
        )

    raise ParseError.MissingTypeAnnotationError(
        f"se esperaba un tipo, se encontro {tok.type.name}",
        line=tok.ln, column=tok.col,
    )


# tokens que pueden ARRANCAR un tipo base (para decidir el inner de 'error').
_TYPE_STARTERS = frozenset({
    *_PRIMITIVE_TOKENS, TokenType.TYPE, TokenType.ERRORTYPE,
    TokenType.IDENTIFIER, TokenType.DUNDER,
    TokenType.FUNCTION, TokenType.L_PAREN,
})


def _parse_error_inner(cursor: Cursor, ctx: ParserContext):
    """El tipo envuelto por ``error``, o ``None`` si ``error`` va solo.

    Voraz y sin retroceso: hay tipo envuelto si el token siguiente arranca un
    tipo. Por eso ``error n;`` es ``error`` seguido del nombre ``n``.
    """
    if cursor.peek().type in _TYPE_STARTERS:
        return parse_type(cursor, ctx)
    return None


# nombres que otros archivos del paquete usan al ejecutar y no pueden importar
# al cargar sin formar un ciclo
from . import type_params as _type_params_module  # noqa: E402
_type_params_module.parse_type = parse_type
from . import function_type as _function_type_module  # noqa: E402
_function_type_module.parse_type = parse_type
