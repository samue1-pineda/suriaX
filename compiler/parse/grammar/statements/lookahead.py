"""Mirar adelante para decidir qué sentencia empieza (declaración, tipo, expresión)."""

from __future__ import annotations

from compiler.syntax.t_types import TokenType
from ...cursor import Cursor


#: tokens que solo pueden empezar un TIPO, nunca una expresion: tras un '('
#: al comienzo de una sentencia dicen que el parentesis agrupa un tipo
_TYPE_ONLY_STARTS = frozenset({
    TokenType.VOID, TokenType.BOOL, TokenType.INT, TokenType.FLOAT,
    TokenType.CHAR, TokenType.STR, TokenType.BYTE, TokenType.ERRORTYPE,
})


def _parenthesized_type_ahead(cursor: Cursor, start: int) -> bool:
    """¿Tras el ``(`` de ``start`` y su ``)`` viene un sufijo de tipo (``?``
    o ``ptr``) seguido de un nombre? Es la forma ``(T ptr)? nombre``, que
    ninguna expresion tiene. Solo se mira para EXPLICAR un error: no decide
    como se lee la sentencia."""
    tokens, i, depth = cursor.tokens, start, 0
    while i < len(tokens):
        t = tokens[i].type
        if t is TokenType.L_PAREN:
            depth += 1
        elif t is TokenType.R_PAREN:
            depth -= 1
            if depth == 0:
                break
        elif t in (TokenType.SEMICOLON, TokenType.L_BRACE, TokenType.R_BRACE,
                   TokenType.EOF):
            return False
        i += 1
    i += 1
    seen_suffix = False
    while i < len(tokens) and tokens[i].type in (TokenType.NULLABLE,
                                                 TokenType.POINTER,
                                                 TokenType.MUTABLE):
        seen_suffix = True
        i += 1
    return seen_suffix and i < len(tokens) and _is_name(tokens[i].type)


def _looks_like_typed_decl(cursor: Cursor) -> bool:
    """¿El nombre nominal en curso (IDENTIFIER o DUNDER) arranca un 'type'
    (var_decl) en vez de una expresion? Se cumple si, saltando la cadena
    cualificada (``.``) y los sufijos de tipo (``?`` y ``ptr [mutable]``),
    aparece OTRO nombre. Es lookahead puro: no consume tokens ni reparsea.

    La cadena cualificada es lo que distingue ``dt.int8 x;`` (declaracion de
    una variable de un tipo de libreria) de ``dt.int8;`` o ``a.b = c;``
    (expresiones). Los sufijos cubren ``String ptr s;`` / ``Nodo? n;``: sin
    saltarlos, un declarador de puntero se tomaria por una expresion (``ptr``
    es keyword, no operador, asi que solo puede estar formando un tipo aqui).
    """
    offset = 1
    while (cursor.peek(offset).type is TokenType.DOT
           and _is_name(cursor.peek(offset + 1).type)):
        offset += 2
    while True:
        t = cursor.peek(offset).type
        if t is TokenType.NULLABLE:
            offset += 1
        elif t is TokenType.POINTER:
            offset += 1
            if cursor.peek(offset).type is TokenType.MUTABLE:
                offset += 1
        else:
            break
    return _is_name(cursor.peek(offset).type)


def _is_name(tok_type: TokenType) -> bool:
    return tok_type is TokenType.IDENTIFIER or tok_type is TokenType.DUNDER
