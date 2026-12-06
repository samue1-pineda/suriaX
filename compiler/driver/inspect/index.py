"""Canal --emit-index: los símbolos del programa para navegar (ir a definición, esquema)."""

from __future__ import annotations

from compiler.errors.InternalCompilerError import InternalCompilerError
from typing import Optional


def emit_index(path: str, *, from_stdin: bool = False,
               source: Optional[str] = None) -> dict:
    """Canal del editor para hover, ir a la definición y completar: los
    diagnósticos de ``--emit-diagnostics`` más el índice del archivo (símbolos
    con tipo, firma, posición y comentario, usos y miembros), en una pasada.

    Sin índice si el parseo no fue limpio. Un fallo al construirlo sale como
    ``ICE000`` entre los diagnósticos, nunca como excepción."""
    from compiler.sema.index import INDEX_VERSION
    vacio = {"index_version": INDEX_VERSION, "symbols": [],
             "references": [], "members": {}}
    estado: dict = {}
    payload = _diagnostics.emit_diagnostics(path, from_stdin=from_stdin, source=source,
                               _estado=estado)
    if "table" not in estado:
        payload.update(vacio)
        return payload
    try:
        from compiler.sema.index import build_index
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


from . import diagnostics as _diagnostics  # noqa: E402  (al final: el ciclo se cierra con el módulo ya completo)
