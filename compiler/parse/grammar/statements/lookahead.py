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
    """¿Es ``(T ptr)? nombre`` (paréntesis, sufijo de tipo y nombre)? Solo sirve para explicar un error."""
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
    """¿El nombre en curso arranca un tipo (``var_decl``) y no una expresión?

    Lo hace si, tras la cadena cualificada y los sufijos ``?``/``ptr
    [mutable]``, viene otro nombre (``dt.int8 x;``, ``Nodo? n;``). No consume
    tokens.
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
