"""Canal --emit-diagnostics: la lista de diagnósticos que pinta el editor."""

from __future__ import annotations

import htims
import os
import sys
from error_handler.InternalCompilerError import InternalCompilerError
from src.frontend.lexer import source_reader
from src.frontend.lexer.lexer import Lexer
from src.frontend.parser.parser import Parser
from typing import Optional
from ..pipeline import load_config
from .extents import _token_extents, _with_extent, _with_file


def emit_diagnostics(path: str, *, from_stdin: bool = False,
                     source: Optional[str] = None,
                     _estado: Optional[dict] = None) -> dict:
    """
    Canal del LSP(Extension): corre el frontend (lexer -> parser -> AST-tipado
    -> Semantica, con resolucion real de .libsrx), emite en stdout un JSON con
    TODOS los diagnosticos y notas
    
    Silencioso (nada a disco/log), rapido (sin HIR ni ejecucion) y exit 0 aunque haya diagnosticos: el cliente los lee del
    JSON, no del exit code (distingue 'compilo con errores' de 'el proceso fallo')
    
    Ante un archivo inexistente devuelve un diagnostico sintetico, no un traceback.

    ``source``: el TEXTO a analizar, para quien lo tiene en memoria (un
    servidor de lenguaje con el buffer del editor). Es lo mismo que
    ``from_stdin`` sin pasar por la entrada estandar, que en un servidor es
    el canal del protocolo. ``path`` sigue anclando las librerias.
    """
    hay_texto = from_stdin or source is not None
    from src.linker_p import nueva_compilacion
    nueva_compilacion()     # la caché del linker es de ESTE análisis

    def _emit(payload: dict) -> dict:
        # Devuelve el DATO, no lo imprime: quien decide que esto salga por
        # stdout es la CLI. Un LSP embebido consume el dict directamente.
        return payload

    # Con --stdin el archivo puede no existir todavia (un buffer sin guardar):
    # la ruta se usa para anclar la resolucion de .libsrx, no para leer.
    if not hay_texto and not os.path.isfile(path):
        return _emit({"file": path, "diagnostics": [{
            "code": "IO000", "message": f"archivo no encontrado: {path}",
            "line": 1, "column": 1, "severity": "critical", "phase": "io"}]})

    from src.frontend.parser.typed_ast import resolve_types
    from src.frontend.semantic import analyze

    config = load_config(path)
    diagnostics: list = []

    # capa HTIMS: sus errores son del PROYECTO (manifiesto o declaraciones),
    # no del buffer abierto, pero el editor tiene que verlos -- van con su
    # propia ruta en 'file'. A diferencia de la compilacion, aqui NO se aborta:
    # dejar el archivo sin analizar por un manifiesto roto seria apagarle los
    # diagnosticos al usuario justo cuando esta arreglando algo.
    _extensions, ext_errors = htims.discover(config)
    for err in ext_errors:
        # el rango degrada a un caracter: un manifiesto no tiene tokens, asi
        # que no hay extension que consultar (misma regla que '_with_extent'
        # cuando el diagnostico no cae sobre el inicio de un token).
        entry = _with_file(err.to_dict(), path)
        entry["end_line"] = entry["line"]
        entry["end_column"] = (entry["column"] or 1) + 1
        diagnostics.append(entry)

    try:
        # Mismo decodificado y normalizado de saltos de linea en ambos casos:
        # un buffer analizado por stdin tiene que dar exactamente los mismos
        # diagnosticos que el mismo texto guardado en disco.
        if source is not None:
            source = source_reader.decode(source.encode("utf-8"), file=path)
        elif from_stdin:
            source = source_reader.decode(sys.stdin.buffer.read(), file=path)
        else:
            source = source_reader.read_file(path)
        lexer = Lexer(source, file=path)
        tokens = lexer.tokenize()
        parser = Parser(tokens)

        # '#test <fase>' se CONSUME igual que en la ruta normal (_run_source la
        # ejecuta antes de parsear). Sin esto la directiva llegaba a
        # 'parse_directive', que no tiene rama para ella, y un archivo valido se
        # reportaba con PAR020.
        parser.consume_test_directive()

        program = parser.parse()

        # El parser recupera en modo PANICO: ante un error de sintaxis lo anota
        # y SALTA tokens para resincronizar, asi que el AST resultante es "el
        # mejor esfuerzo posible" (ver parse_program). Lo que la recuperacion se
        # trago no esta en la tabla de simbolos, y cada uso de ello se reportaria
        # como no declarado: un solo token suelto producia
        # "'foo' no esta declarado" contra una funcion declarada tres lineas mas
        # abajo. Las fases que LEEN ese AST solo corren si el parseo fue limpio.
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
            #to_dict() ya trae la severidad real (critical / panic / ...)
            diagnostics.append(_with_extent(_with_file(err.to_dict(), path), extents))
        for note in notes:
            diagnostics.append(_with_extent({
                "code": note.get("code"), "message": note.get("message"),
                "line": note.get("line"), "column": note.get("column"),
                "file": note.get("file") or path, "severity": "note",
                "phase": "linker"}, extents))
    except Exception as exc:  # noqa: BLE001 - NUNCA romper el canal del editor con un traceback
        # El editor solo ve este mensaje, asi que tiene que bastar para saber
        # QUE fallo: el tipo de la excepcion y el sitio del compilador donde
        # ocurrio (el frame mas profundo del propio proyecto). Un 'ICE000: too
        # many values to unpack' sin mas obliga a reproducirlo a ciegas. Lo
        # arma la misma clase que usa la CLI: un solo formato de ICE.
        ice = InternalCompilerError.desde(exc, phase="canal de diagnosticos",
                                          file=path)
        mensaje = ice.message
        # SURIAX_ICE_TRACEBACK=1 anade la traza completa al mensaje: para
        # depurar sin tener que reproducir el fallo fuera del editor.
        if os.environ.get("SURIAX_ICE_TRACEBACK") == "1":
            mensaje += "\n" + ice.render()
        # linea/columna 1: el editor necesita una posicion donde pintar el
        # diagnostico, aunque un ICE no ocurra en una linea del fuente.
        diagnostics.append({
            "code": ice.code, "message": mensaje,
            "line": 1, "column": 1, "severity": ice.severity,
            "phase": "internal"})

    return _emit({"file": path, "diagnostics": diagnostics})


# Nombres que archivos anteriores de este paquete usan al ejecutar y que
# no podían importar al cargar sin formar un ciclo: se los da este archivo.
from . import index as _index_module  # noqa: E402
_index_module.emit_diagnostics = emit_diagnostics
