"""Saltar comentarios de línea y de bloque."""

from __future__ import annotations

from suriax_errors import lex_error


def skip_line_comment(lx) -> None:
    """Salta ``// ...`` hasta el fin de linea (sin consumir el '\\n')."""
    src = lx.source
    n = lx.length
    pos = lx.pos + 2  # saltar '//'
    while pos < n and src[pos] != "\n":
        pos += 1
    lx.jump_to(pos)


def skip_block_comment(lx) -> None:
    """Salta ``/- ... -/`` (puede abarcar varias lineas).

    Lanza :class:`UnterminatedCommentError` (LEX004) si no se cierra.
    """
    src = lx.source
    n = lx.length
    start_col = lx.col
    start_ln = lx.ln
    pos = lx.pos + 2  # saltar '/-'

    while pos < n - 1:
        if src[pos] == "-" and src[pos + 1] == "/":
            lx.jump_to(pos + 2)
            return
        pos += 1

    # llegamos al final sin cerrar
    lx.jump_to(n)
    raise lex_error.UnterminatedCommentError(
        "comentario multilinea sin cerrar",
        line=start_ln,
        column=start_col,
        file=lx.file,
    )
