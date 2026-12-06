"""Canal --emit-diagnostics: la lista de diagnósticos que pinta el editor."""

from __future__ import annotations

import compiler.htims as htims
import os
import sys
from compiler.errors.InternalCompilerError import InternalCompilerError
from compiler.lexer import source_reader
from compiler.lexer.lexer import Lexer
from compiler.parse.parser import Parser
from typing import Optional
from ..pipeline import load_config
from .extents import _token_extents, _with_extent, _with_file


def emit_diagnostics(path: str, *, from_stdin: bool = False,
                     source: Optional[str] = None,
                     _estado: Optional[dict] = None) -> dict:
    """Canal del editor (``--emit-diagnostics``): todos los diagnósticos y notas
    de un archivo, como dict.

    Corre lexer -> parser -> AST-tipado -> Semántica (con las librerías
    reales), sin escribir nada ni emitir HIR. Un archivo inexistente o un
    fallo interno salen como diagnóstico, nunca como excepción.

    ``source``: el texto a analizar si quien llama lo tiene en memoria (un
    servidor de lenguaje); ``path`` sigue anclando las librerías.
    """
    hay_texto = from_stdin or source is not None
    from compiler.linker import nueva_compilacion
    nueva_compilacion()     # la caché del linker es de ESTE análisis

    def _emit(payload: dict) -> dict:
        # devuelve el dato; imprimirlo es cosa de la CLI
        return payload

    # con --stdin el archivo puede no existir: la ruta solo ancla las librerías
    if not hay_texto and not os.path.isfile(path):
        return _emit({"file": path, "diagnostics": [{
            "code": "IO000", "message": f"archivo no encontrado: {path}",
            "line": 1, "column": 1, "severity": "critical", "phase": "io"}]})

    from compiler.parse.typed_ast import resolve_types
    from compiler.sema import analyze

    config = load_config(path)
    diagnostics: list = []

    # HTIMS: errores del proyecto con su propia ruta; aquí no se aborta (ver
    # docs/source/internals/driver.md)
    _extensions, ext_errors = htims.discover(config)
    for err in ext_errors:
        # rango de un carácter: un manifiesto no tiene tokens
        entry = _with_file(err.to_dict(), path)
        entry["end_line"] = entry["line"]
        entry["end_column"] = (entry["column"] or 1) + 1
        diagnostics.append(entry)

    try:
        # mismo decodificado que en disco: stdin y disco dan lo mismo
        if source is not None:
            source = source_reader.decode(source.encode("utf-8"), file=path)
        elif from_stdin:
            source = source_reader.decode(sys.stdin.buffer.read(), file=path)
        else:
            source = source_reader.read_file(path)
        lexer = Lexer(source, file=path)
        tokens = lexer.tokenize()
        parser = Parser(tokens)

        # '#test <fase>' se consume como en la compilación (si no, PAR020)
        parser.consume_test_directive()

        program = parser.parse()

        # tras un error de sintaxis el AST es el de la recuperación en modo
        # pánico: lo saltado daría SEM001 falsos, así que las fases que lo leen
        # solo corren si el parseo fue limpio
        parsed_clean = not lexer.errors and not parser.ctx.errors

        sem_errors: tuple = ()
        notes: list = []
        if parsed_clean:
            resolve_types(program)
            libraries: dict = {}
            _table, sem_errors = analyze(
                program, source_path=path, config=config, notes=notes,
                libraries=libraries)
            if _estado is not None:
                # para '--emit-index': lo que la Semantica ya calculo
                _estado.update(program=program, table=_table, source=source,
                               libraries=libraries)

        extents = _token_extents(tokens)
        for err in (*lexer.errors, *parser.ctx.errors, *sem_errors):
            diagnostics.append(_with_extent(_with_file(err.to_dict(), path), extents))
        for note in notes:
            diagnostics.append(_with_extent({
                "code": note.get("code"), "message": note.get("message"),
                "line": note.get("line"), "column": note.get("column"),
                "file": note.get("file") or path, "severity": "note",
                "phase": "linker"}, extents))
    except Exception as exc:  # noqa: BLE001 - NUNCA romper el canal del editor con un traceback
        # el editor solo ve el mensaje: lo arma InternalCompilerError con la
        # excepción y el sitio del compilador, igual que en la CLI
        ice = InternalCompilerError.desde(exc, phase="canal de diagnosticos",
                                          file=path)
        mensaje = ice.message
        # SURIAX_ICE_TRACEBACK=1 añade la traza completa al mensaje
        if os.environ.get("SURIAX_ICE_TRACEBACK") == "1":
            mensaje += "\n" + ice.render()
        # 1:1: el editor necesita una posición donde pintarlo
        diagnostics.append({
            "code": ice.code, "message": mensaje,
            "line": 1, "column": 1, "severity": ice.severity,
            "phase": "internal"})

    return _emit({"file": path, "diagnostics": diagnostics})


# 'index' necesita estos nombres al ejecutar y no puede importarlos al
# cargar sin formar un ciclo
from . import index as _index_module  # noqa: E402
_index_module.emit_diagnostics = emit_diagnostics
