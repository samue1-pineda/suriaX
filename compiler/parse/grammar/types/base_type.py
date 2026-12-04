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
    # sufijos postfijos, aplicados en el orden en que se escriben (izq->der):
    # 'char? ptr' != 'char ptr?' (ver el docstring del modulo).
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
        # 'error T' (union T-o-error) o 'error' a secas. El inner es OTRO
        # 'type' completo; ausente si lo que sigue no arranca un tipo
        # ('error n;' -> 'error' solo, 'n' es el nombre del binding).
        cursor.advance()
        inner = _parse_error_inner(cursor, ctx)
        return ast.ErrorTypeExpr(ln=tok.ln, col=tok.col, inner=inner)

    if tok.type is TokenType.TYPE:
        # el METATIPO: 'fn f() -> type' devuelve un tipo como valor.
        cursor.advance()
        return ast.MetaTypeExpr(ln=tok.ln, col=tok.col)

    if tok.type is TokenType.FUNCTION:
        return _parse_function_type(cursor, ctx)

    if tok.type is TokenType.L_PAREN:
        # tipo ENTRE PARENTESIS: existe por el tipo funcion. Lo que sigue a
        # su flecha es del retorno ('fn(int) -> int?' devuelve 'int?'), asi
        # que una funcion que puede faltar solo se puede escribir agrupando:
        # '(fn(int) -> int)?'. Los sufijos de fuera los aplica 'parse_type'.
        cursor.advance()
        inner = parse_type(cursor, ctx)
        cursor.expect(TokenType.R_PAREN)
        return inner

    if tok.type is TokenType.IDENTIFIER and tok.lexeme == "self":
        # 'self' en posicion de tipo es el placeholder del tipo que hara
        # '@impl' (solo valido dentro de un prototipo de trait; la Semantica
        # lo rechaza en otra posicion). NO es keyword: 'self' sigue usable como
        # nombre de variable/parametro. No se cualifica ('self.x' no es un tipo).
        cursor.advance()
        return ast.SelfTypeExpr(ln=tok.ln, col=tok.col)

    if tok.type is TokenType.IDENTIFIER or tok.type is TokenType.DUNDER:
        # DUNDER: un tipo nominal declarado con nombre '__x__' (ver
        # Cursor.expect_name) tambien debe poder REFERENCIARSE como tipo
        # (p. ej. '__opaque__ ptr'), no solo declararse.
        cursor.advance()
        name = _qualified_name(cursor, tok.lexeme)
        # ARGUMENTOS DE TIPO ('Vector<int>'). Aqui '<' no puede ser una
        # comparacion —estamos en posicion de TIPO, no de expresion—, asi que
        # no hay ambiguedad estilo C++ que resolver: si sigue un '<', son
        # argumentos. Reusa la misma regla que 'cast<T>(x)'.
        args = parse_type_args(cursor, ctx) if cursor.check(TokenType.LESS) else []
        return ast.NominalTypeExpr(ln=tok.ln, col=tok.col, name=name, args=args)

    if tok.type is TokenType.POINTER:
        # forma prefija ('ptr char') retirada: 'ptr' es sufijo postfijo.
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

    Regla GREEDY sin backtracking: hay inner sii el token siguiente arranca
    un tipo. Asi ``error int n`` -> ``error<int>`` + nombre ``n``;
    ``fn f() -> error`` (sigue ``;``) -> ``error`` sola. La unica forma no
    escribible es un binding de tipo ``error`` puro seguido de nombre
    (``error n;``): usa ``error void n;`` o reordena — caso marginal."""
    if cursor.peek().type in _TYPE_STARTERS:
        return parse_type(cursor, ctx)
    return None


# Nombres que archivos anteriores de este paquete usan al ejecutar y que
# no podían importar al cargar sin formar un ciclo: se los da este archivo.
from . import type_params as _type_params_module  # noqa: E402
_type_params_module.parse_type = parse_type
from . import function_type as _function_type_module  # noqa: E402
_function_type_module.parse_type = parse_type
