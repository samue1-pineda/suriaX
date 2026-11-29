"""Las unidades ``.libsrx`` que un programa importa: compilarlas y volcarlas."""

from __future__ import annotations

import os
from typing import Optional

from include import ast_nodes as ast
from src.frontend.lexer import source_reader
from src.frontend.lexer.lexer import Lexer
from src.frontend.parser.parser import Parser
from error_handler.error import blocks

from ..reporting import Reporter, SilentReporter
from .diagnostics import phase_heading
from .tooling_bridge import compilerconfig


def build_library_units(libraries: dict, config: dict, *,
                        hir_text: bool = False,
                        reporter: Optional[Reporter] = None,
                        log=None, hir_schema: int = 2) -> tuple:
    """Compila cada unidad ``.libsrx`` cargada y devuelve SUS BYTES.

    Recorre un *worklist*: si una librería importa otras, sus unidades se
    encolan también (cada ``Module`` referencia solo las suyas). Cada unidad
    corre su PROPIO pipeline completo (la carga del import solo llegó a la
    pasada 1).

    Un PAQUETE llega como su carpeta: la unidad que se compila es su archivo
    padre (``main.libsrx``); sus submódulos vienen aparte, ya calificados
    (``IO.stdp``), porque la Semántica los registró al resolver el import.

    Construir y ESCRIBIR están separados a propósito: el mismo recorrido lo
    necesitan quien vuelca los ``.phir`` a disco (:func:`emit_library_units`)
    y quien solo quiere los bytes para dárselos a otro proceso — el
    playground los pone junto al módulo principal en un temporal. Duplicar el
    worklist para eso habría sido mantener dos veces la misma pregunta.

    Devuelve ``({alias: (bytes, texto|None, ruta)}, error|None)``.
    """
    from src.frontend.semantic import analyze
    from src.frontend.parser.typed_ast import resolve_types
    from src.HIR.emmit_IR import build_module, module_to_text, serialize
    from src.linker_p.resolver import PACKAGE_PARENT, package_parent, ruta_publica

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
            # un PAQUETE es una carpeta: la unidad ejecutable es su archivo
            # PADRE ('main.libsrx'), los submódulos NO se emiten desde aquí,cada uno llegó a 'libraries' como su propia unidad 
            parent = package_parent(lib_path, os.path.basename(lib_path))
            if parent is None:  # pragma: no cover - el linker ya lo exigio (linker_p/)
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
        # El alias del '#export' (la ÚLTIMA declaración del archivo, igual
        # que lo lee el linker). Hace falta aquí porque esta pasada vuelve a
        # analizar la librería por su cuenta para emitir su .phir: sin él sus
        # tipos saldrían sin calificar y no coincidirían con los que ya
        # registró el consumidor.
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
            # Se dicen CUALES: antes solo salía "la unidad tiene errores", y
            # como el consumidor ya había compilado sin quejas, no había
            # forma de saber qué fallaba ni dónde.
            titulo = phase_heading(f"de la unidad '{alias}' ({lib_path})",
                                   diagnosticos)
            reporter.diagnostics(titulo, diagnosticos)
            if log is not None:
                log.error_batch(diagnosticos, source_file=lib_path)
        if blocks(diagnosticos):
            # solo lo que BLOQUEA impide emitir la unidad: un aviso (un
            # 'match' no exhaustivo, codigo inalcanzable) se dice y se sigue,
            # igual que en el programa principal. Antes cualquier aviso en
            # una libreria dejaba el programa sin poder ejecutarse.
            failed = f"la unidad '{alias}' tiene errores; su .phir no se emitió"
            reporter.warn(f"  {failed}")
            continue

        # la ruta PUBLICA (reproducible): relativa a la stdlib o al proyecto
        # el MISMO esquema que el programa principal ('--hir-schema'): las
        # unidades viajan juntas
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
    """Escribe un ``<alias>.phir`` (+ ``.txt``) por unidad ``.libsrx`` cargada.

    Los ``.phir`` quedan junto al del módulo principal, así el module-linker
    del consumidor los resuelve por ruta relativa. Quien decide QUÉ unidades
    hay y las compila es :func:`build_library_units`; esto solo las vuelca.

    Devuelve un mensaje de error (str) si alguna unidad no pudo generarse.
    """
    reporter = reporter or SilentReporter()
    # JUNTO al .phir principal (su carpeta real), no en 'dumps/' a secas: con
    # '--emit-hir otro/sitio.phir' las unidades quedaban en 'dumps/' y el
    # principal no se podia cargar (con 'target: native' era un ICE000).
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
