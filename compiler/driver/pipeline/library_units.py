"""Las unidades ``.libsrx`` que un programa importa: compilarlas y volcarlas."""

from __future__ import annotations

import os
from typing import Optional

from compiler.syntax import ast_nodes as ast
from compiler.lexer import source_reader
from compiler.lexer.lexer import Lexer
from compiler.parse.parser import Parser
from compiler.errors.error import blocks

from ..reporting import Reporter, SilentReporter
from .diagnostics import phase_heading
from .tooling_bridge import compilerconfig


def build_library_units(libraries: dict, config: dict, *,
                        hir_text: bool = False,
                        reporter: Optional[Reporter] = None,
                        log=None, hir_schema: int = 2) -> tuple:
    """Compila cada unidad ``.libsrx`` cargada y devuelve sus bytes.

    Recorre un worklist (las librerías que importa una librería se encolan) y
    cada unidad corre su propio pipeline. De un paquete se compila su archivo
    padre; sus submódulos llegan aparte, ya calificados (``IO.stdp``).
    Construir y escribir están separados: el playground solo quiere los bytes.

    Devuelve ``({alias: (bytes, texto|None, ruta)}, error|None)``.
    """
    from compiler.sema import analyze
    from compiler.parse.typed_ast import resolve_types
    from compiler.hir.emmit_IR import build_module, module_to_text, serialize
    from compiler.linker.resolver import PACKAGE_PARENT, package_parent, ruta_publica

    reporter = reporter or SilentReporter()
    pending = dict(libraries)
    done: set = set()
    failed: Optional[str] = None
    unidades: dict = {}

    while pending:
        alias, lib_path = pending.popitem()
        if alias in done:
            continue
        done.add(alias)
        if os.path.isdir(lib_path):
            # de un paquete se emite el padre; cada submódulo es su propia unidad
            parent = package_parent(lib_path, os.path.basename(lib_path))
            if parent is None:  # pragma: no cover - el linker ya lo exigió
                failed = (f"el paquete '{alias}' no tiene archivo padre "
                          f"('{PACKAGE_PARENT}'); su .phir no se emitió")
                reporter.warn(f"  {failed}")
                continue
            lib_path = parent

        lib_source = source_reader.read_file(lib_path)
        lib_lexer = Lexer(lib_source, file=lib_path)
        lib_parser = Parser(lib_lexer.tokenize())
        lib_program = lib_parser.parse()
        resolve_types(lib_program)
        sub_libs: dict = {}
        # el alias del '#export' (la última declaración): sin él los tipos de
        # la unidad saldrían sin calificar y no coincidirían con el consumidor
        export = lib_program.items[-1] if lib_program.items else None
        unidad = export.alias if isinstance(export, ast.ExportDirective) else ""
        lib_table, lib_errors = analyze(
            lib_program, source_path=lib_path, config=config,
            libraries=sub_libs, unit=unidad,
        )
        for sub_alias, sub_path in sub_libs.items():
            if sub_alias not in done:
                pending[sub_alias] = sub_path

        diagnosticos = [*lib_lexer.errors, *lib_parser.ctx.errors, *lib_errors]
        if diagnosticos:
            # se dicen cuáles: el consumidor ya compiló sin quejas
            titulo = phase_heading(f"de la unidad '{alias}' ({lib_path})",
                                   diagnosticos)
            reporter.diagnostics(titulo, diagnosticos)
            if log is not None:
                log.error_batch(diagnosticos, source_file=lib_path)
        if blocks(diagnosticos):
            # solo lo que bloquea impide emitir la unidad; un aviso se dice y se sigue
            failed = f"la unidad '{alias}' tiene errores; su .phir no se emitió"
            reporter.warn(f"  {failed}")
            continue

        # ruta pública (reproducible) y el mismo esquema que el programa
        module, hir_errors = build_module(
            lib_program, lib_table, source_file=ruta_publica(lib_path, config),
            libraries=sub_libs, schema_version=hir_schema,
        )
        if hir_errors:
            reporter.diagnostics(f"errores del HIR ({alias})", hir_errors)
            if log is not None:
                log.error_batch(hir_errors, source_file=lib_path)
            failed = f"la unidad '{alias}' no pudo emitirse"
            continue

        unidades[alias] = (serialize(module),
                           module_to_text(module) if hir_text else None,
                           lib_path)

    return unidades, failed


def emit_library_units(libraries: dict, config: dict, log,
                       times: dict, *, hir_text: bool = False,
                       reporter: Optional[Reporter] = None,
                       destino: Optional[str] = None,
                       hir_schema: int = 2) -> Optional[str]:
    """Escribe un ``<alias>.phir`` (+ ``.txt``) por unidad ``.libsrx`` junto
    al ``.phir`` principal, para que el consumidor las resuelva por ruta
    relativa. Devuelve un mensaje de error si alguna no pudo generarse."""
    reporter = reporter or SilentReporter()
    # en la carpeta real del .phir principal (puede no ser 'dumps/')
    dumps_dir = destino or compilerconfig.dumps_dir(config)
    unidades, failed = build_library_units(
        libraries, config, hir_text=hir_text, reporter=reporter, log=log,
        hir_schema=hir_schema)
    for alias, (data, text, lib_path) in unidades.items():
        out = compilerconfig.dump_hir(
            data, source_path=lib_path, config=config,
            out_path=os.path.join(dumps_dir, f"{alias}.phir"), text=text,
        )
        reporter.info(f"  unidad '{alias}': {len(data)} bytes -> {out}"
                      f"{' (+ .txt)' if text else ''}")
    return failed
