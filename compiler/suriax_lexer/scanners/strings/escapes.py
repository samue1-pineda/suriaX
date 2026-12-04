"""Escapes y el final de un literal de cadena o de carácter."""

from __future__ import annotations



_ESCAPES = {
    "n": "\n",
    "t": "\t",
    "r": "\r",
    "0": "\0",
    "\\": "\\",
    '"': '"',
    "'": "'",
}


def _string_end(src: str, n: int, pos: int) -> int:
    """Posicion tras el cierre del string actual (recuperacion de errores).

    Avanza desde ``pos`` hasta justo despues de la comilla de cierre ``"`` o,
    si no la hay, hasta el fin de linea. Asi, ante un error *dentro* de un
    string ya abierto, el lexer reanuda en un limite sano y no interpreta el
    resto del literal como codigo (evita errores en cascada).
    """
    while pos < n and src[pos] != "\n":
        if src[pos] == "\\":
            pos += 2
            continue
        if src[pos] == '"':
            return pos + 1
        pos += 1
    return pos


def _char_end(src: str, n: int, pos: int) -> int:
    """Como :func:`_string_end`, para un literal de caracter (``'``)."""
    while pos < n and src[pos] != "\n":
        if src[pos] == "\\":
            pos += 2
            continue
        if src[pos] == "'":
            return pos + 1
        pos += 1
    return pos
