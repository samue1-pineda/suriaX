"""Canal --emit-index: los símbolos del programa para navegar (ir a definición, esquema)."""

from __future__ import annotations

from error_handler.InternalCompilerError import InternalCompilerError
from typing import Optional


def emit_index(path: str, *, from_stdin: bool = False,
               source: Optional[str] = None) -> dict:
    """Canal del LSP para hover, ir a la definicion y completar: los
    diagnosticos (lo mismo que ``--emit-diagnostics``) MAS el indice del
    archivo —sus simbolos con tipo, firma, posicion y comentario, donde se usa
    cada uno y que va despues de un ``.``— en UNA sola pasada del frontend
    (ver ``src/frontend/semantic/index.py``). Sin indice si el parseo no fue
    limpio: un arbol recuperado en modo panico no es de fiar.

    Construir el indice tambien puede fallar, y el canal tiene la misma regla
    que el de diagnosticos: nunca un traceback. Un fallo aqui sale como
    ``ICE000`` entre los diagnosticos, con el indice vacio; antes escapaba
    como excepcion (el primer consumidor en atraparlo fue el LSP)."""
    from src.frontend.semantic.index import INDEX_VERSION
    vacio = {"index_version": INDEX_VERSION, "symbols": [],
             "references": [], "members": {}}
    estado: dict = {}
    payload = emit_diagnostics(path, from_stdin=from_stdin, source=source,
                               _estado=estado)
    if "table" not in estado:
        payload.update(vacio)
        return payload
    try:
        from src.frontend.semantic.index import build_index
        payload.update(build_index(estado["program"], estado["table"], path=path,
                                   source=estado["source"],
                                   libraries=estado["libraries"]))
    except Exception as exc:  # noqa: BLE001 - el canal nunca lanza
        ice = InternalCompilerError.desde(exc, phase="indice del editor",
                                          file=path)
        payload["diagnostics"].append({
            "code": "ICE000", "message": ice.message, "line": 1, "column": 1,
            "end_line": 1, "end_column": 2, "severity": "panic",
            "phase": "index", "file": path})
        payload.update(vacio)
    return payload
