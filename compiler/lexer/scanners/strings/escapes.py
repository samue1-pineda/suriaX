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
    """Posición tras la ``"`` de cierre (o el fin de línea): donde reanudar tras un error.

    Reanudar dentro del literal leería su resto como código y daría errores
    en cascada.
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
