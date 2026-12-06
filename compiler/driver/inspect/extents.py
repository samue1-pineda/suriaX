"""Posiciones para el editor: la extensión de un token y el archivo de un diagnóstico."""

from __future__ import annotations



def _token_extents(tokens) -> dict:
    """Índice ``(línea, columna) -> (línea_fin, columna_fin)`` de cada token.

    Da el rango de un diagnóstico a partir de su inicio, sin cambiar ningún
    ``raise``. Un lexema multilínea se cuenta como tal.
    """
    extents: dict = {}
    for tok in tokens:
        lexeme = tok.lexeme or ""
        if "\n" in lexeme:
            saltos = lexeme.count("\n")
            end = (tok.ln + saltos, len(lexeme.rsplit("\n", 1)[1]) + 1)
        else:
            end = (tok.ln, tok.col + max(len(lexeme), 1))
        # manda el primero: la recuperación del lexer puede emitir uno sintético encima
        extents.setdefault((tok.ln, tok.col), end)
    return extents


def _with_extent(entry: dict, extents: dict) -> dict:
    """Anota ``end_line``/``end_column`` desde el token que empieza ahí; si no
    cae sobre el inicio de un token, el rango es de un carácter."""
    start = (entry.get("line"), entry.get("column"))
    end_line, end_column = extents.get(start, (start[0], (start[1] or 1) + 1))
    entry["end_line"] = end_line
    entry["end_column"] = end_column
    return entry


def _with_file(entry: dict, path: str) -> dict:
    """Rellena ``file`` cuando el error no lo trae (parser y Semántica no
    conocen la ruta)."""
    if entry.get("file") is None:
        entry["file"] = path
    return entry
