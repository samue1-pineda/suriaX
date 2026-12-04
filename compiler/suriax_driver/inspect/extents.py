"""Posiciones para el editor: la extensión de un token y el archivo de un diagnóstico."""

from __future__ import annotations



def _token_extents(tokens) -> dict:
    """Indice ``(linea, columna) -> (linea_fin, columna_fin)`` de cada token.

    Un diagnostico se levanta con la posicion de INICIO de un token, y el token
    conoce su lexema: de ahi sale el final sin que ningun sitio de ``raise`` tenga
    que cambiar. Es la unica forma barata de dar un RANGO, que es lo que un editor
    necesita para subrayar; con solo el inicio, un consumidor no puede saber
    cuanto marcar y termina subrayando un caracter o inventandose el tramo.

    Un lexema multilinea (una cadena con saltos, un ``RAW_BLOCK``) se cuenta como
    lo que es, no como si acabara en su propia linea.
    """
    extents: dict = {}
    for tok in tokens:
        lexeme = tok.lexeme or ""
        if "\n" in lexeme:
            saltos = lexeme.count("\n")
            end = (tok.ln + saltos, len(lexeme.rsplit("\n", 1)[1]) + 1)
        else:
            end = (tok.ln, tok.col + max(len(lexeme), 1))
        # El primer token de una posicion manda: los siguientes no existen (dos
        # tokens no empiezan en el mismo sitio), pero un lexer con recuperacion
        # podria emitir uno sintetico encima.
        extents.setdefault((tok.ln, tok.col), end)
    return extents


def _with_extent(entry: dict, extents: dict) -> dict:
    """Anota ``end_line``/``end_column`` a partir del token que empieza ahi.

    Si el diagnostico no cae sobre el inicio de un token -- posible cuando lo
    levanta una fase que ya no habla de tokens -- el rango degrada a un solo
    caracter, que es exactamente lo que se sabe.
    """
    start = (entry.get("line"), entry.get("column"))
    end_line, end_column = extents.get(start, (start[0], (start[1] or 1) + 1))
    entry["end_line"] = end_line
    entry["end_column"] = end_column
    return entry


def _with_file(entry: dict, path: str) -> dict:
    """Rellena ``file`` cuando el error no lo trae.

    Solo el lexer recibe la ruta al construirse; parser y semantica levantan sus
    errores con linea/columna y nada mas, asi que el canal salia con
    ``"file": null`` en la mayoria de los diagnosticos. El canal SI conoce la
    ruta, y un consumidor que agrupe por archivo la necesita.
    """
    if entry.get("file") is None:
        entry["file"] = path
    return entry
