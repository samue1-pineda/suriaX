"""Carga de un archivo ``.libsrx``/``.srcx``: lexer -> parser -> AST-tipado -> recolección.

Valida que el último item sea un ``#export`` y recolecta las declaraciones
en un contexto semántico propio, aislado del consumidor. Que el alias
coincida con el nombre importado lo comprueba :func:`validated_alias`.
"""

from __future__ import annotations

import os
from typing import List, Optional

try:
    from compiler.syntax import ast_nodes as ast
    from compiler.errors import SemanticError
except ImportError:  # pragma: no cover - ejecucion directa
    from compiler.syntax import ast_nodes as ast  # type: ignore
    import SemanticError  # type: ignore

from .library import LoadedLibrary

NOTE_SRCX_AS_LIB = "NOTE001"


def validated_alias(library: LoadedLibrary, lib: str, errors: List,
                    ln: int, col: int) -> Optional[LoadedLibrary]:
    """``library`` si el alias de su ``#export`` coincide con ``lib`` (sin
    distinguir mayúsculas); si no, añade ``SEM010`` a ``errors`` y devuelve
    ``None``."""
    if library.alias == lib or library.alias.lower() == lib.lower():
        return library

    # 'library.path' es un archivo o, en un paquete, la carpeta
    base = os.path.basename(library.path)
    what = f"el paquete '{base}/'" if os.path.isdir(library.path) else f"'{base}'"
    errors.append(SemanticError.InvalidLibraryError(
        f"{what} exporta '{library.alias}', no '{lib}' (el alias de "
        "'#export' debe coincidir con el nombre del import)",
        line=ln, column=col,
    ))
    return None


def _en_archivo(error, path: str) -> None:
    """Ubica ``error`` en ``path`` (el parser no sabe de qué archivo vienen
    sus tokens, así que sus errores nacen sin archivo)."""
    error.file = path
    error.loc = error._coerce_location(None, error.line, error.column, path)


def reubicar(error, ln: int, col: int) -> None:
    """Lleva ``error`` a la línea ``ln``/``col`` del archivo que se compila
    (sin archivo propio: el del consumidor)."""
    error.line, error.column, error.file = ln, col, None
    error.loc = error._coerce_location(None, ln, col, None)


def parse_and_collect(
    lib: str, path: str, config, errors: List, notes, ln: int, col: int,
    *, expect_package: bool,
) -> Optional[LoadedLibrary]:
    """Parsea y recolecta ``path``; ``None`` si no es una librería usable
    (el diagnóstico queda en ``errors``). ``lib`` solo ubica diagnósticos:
    el alias de la librería es el de su ``#export``.
    """
    # diferidos: un fuente sin '#import' no carga el pipeline de parseo
    from compiler.lexer import source_reader
    from compiler.lexer.lexer import Lexer
    from compiler.parse.parser import Parser
    from compiler.parse.typed_ast import resolve_types

    source = source_reader.read_file(path)
    lexer = Lexer(source, file=path)
    tokens = lexer.tokenize()
    parser = Parser(tokens)
    program = parser.parse()

    if lexer.errors or parser.ctx.errors:
        # cada error con su archivo y su posición; el SEM010, en la línea del
        # '#import' del consumidor
        internos = (*lexer.errors, *parser.ctx.errors)
        for error in internos:
            if not getattr(error, "file", None):
                _en_archivo(error, path)
            errors.append(error)
        errors.append(SemanticError.InvalidLibraryError(
            f"la librería '{lib}' ({os.path.basename(path)}) no compila: "
            f"{len(internos)} error(es) léxico(s)/sintáctico(s), cada uno con "
            "su posición en ese archivo",
            line=ln, column=col,
        ))
        return None

    export = _validated_export(program, path, errors, ln, col,
                               expect_package=expect_package)
    if export is None:
        return None

    resolve_types(program)

    from compiler.sema import collect
    from compiler.sema.context import SemanticContext
    from compiler.sema.symbol_table import SymbolTable

    # con la unidad, sus tipos nacen calificados ('a.Node')
    lib_ctx = SemanticContext(SymbolTable(), source_path=path, config=config,
                              unit=export.alias)
    collect.run(program, lib_ctx)
    if notes is not None and lib_ctx.notes:
        notes.extend(lib_ctx.notes)
    if lib_ctx.errors:
        # se reportan una vez, aquí, con la ruta de la librería
        for err in lib_ctx.errors:
            err.file = err.file or path
            if err.loc is not None and getattr(err.loc, "file", None) is None:
                err.loc.file = path
        errors.extend(lib_ctx.errors)

    # cuerpos genéricos: lo que copia cada uno viaja en su Symbol (el
    # consumidor lo usa para SEM038). Sus diagnósticos salen al emitir el
    # .phir de la unidad, no aquí.
    if not lib_ctx.errors:
        from compiler.sema import scope_resolver
        antes = (len(lib_ctx.errors), len(lib_ctx.notes))
        scope_resolver.run_generics(program, lib_ctx)
        del lib_ctx.errors[antes[0]:]
        del lib_ctx.notes[antes[1]:]

    scope = lib_ctx.table.global_scope
    # el contrato público va en nombres canónicos: las anotaciones dicen
    # 'Node' y el tipo declarado ya se llama 'a.Node'
    _canonicalizar(scope.values, scope)
    _canonicalizar(scope.types, scope)
    # también métodos, hooks y conversiones
    _canonicalizar(lib_ctx.table.dunders, scope)
    _canonicalizar(lib_ctx.table.hooks, scope)
    _canonicalizar(lib_ctx.table.casts, scope)
    # 'internal' nunca se exporta (se filtra aquí, también en hooks y
    # conversiones); 'private' sí viaja y el consumidor decide si lo ve
    # ('collect.define_import')
    return LoadedLibrary(
        alias=export.alias,
        path=path,
        values=_without_internal(scope.values),
        types=_without_internal(scope.types),
        hooks=_without_internal(lib_ctx.table.hooks),
        casts=_without_internal(lib_ctx.table.casts),
        dunders=_without_internal(lib_ctx.table.dunders),
        internos={n: "internal" for n, s in {**scope.types, **scope.values}.items()
                  if getattr(s, "visibility", None) == "internal"},
    )


def _without_internal(symbols: dict) -> dict:
    """Copia de un dict ``clave -> Symbol`` sin los ``internal`` (filtra por
    el valor, así vale para cualquier clave)."""
    return {key: sym for key, sym in symbols.items()
            if getattr(sym, "visibility", None) != "internal"}


def _canonicalizar(simbolos, scope, vistos=None) -> None:
    """Reescribe en sitio los tipos de ``simbolos`` con su nombre canónico.

    En sitio porque el mismo ``Symbol`` está en el scope y en los
    ``members`` de su tipo. ``vistos`` corta los tipos recursivos.
    """
    from compiler.sema import type_service

    if vistos is None:
        vistos = set()
    for symbol in simbolos.values():
        if id(symbol) in vistos:
            continue
        vistos.add(id(symbol))
        symbol.type = type_service.canonical(symbol.type, scope)
        if symbol.param_types is not None:
            symbol.param_types = tuple(
                type_service.canonical(p, scope) for p in symbol.param_types)
        if symbol.members:
            _canonicalizar(symbol.members, scope, vistos)


def _validated_export(program: ast.Program, path: str, errors: List,
                      ln: int, col: int, *,
                      expect_package: bool) -> Optional[ast.ExportDirective]:
    export = program.items[-1] if program.items else None
    if not isinstance(export, ast.ExportDirective):
        errors.append(SemanticError.InvalidLibraryError(
            f"'{os.path.basename(path)}' no termina en '#export [as] <alias>' "
            "(obligatorio en toda librería)",
            line=ln, column=col, file=path,
        ))
        return None
    if expect_package and not export.package:
        errors.append(SemanticError.InvalidLibraryError(
            f"'{os.path.basename(path)}' es el padre de un paquete pero no "
            "termina en '#export package as <alias>'",
            line=ln, column=col, file=path,
        ))
        return None
    if not expect_package and export.package:
        errors.append(SemanticError.InvalidLibraryError(
            f"'{os.path.basename(path)}' declara '#export package' pero no es "
            f"el padre de un paquete (debe llamarse 'main.libsrx' o como su carpeta)",
            line=ln, column=col, file=path,
        ))
        return None
    return export


__all__ = ["parse_and_collect", "validated_alias", "NOTE_SRCX_AS_LIB"]
