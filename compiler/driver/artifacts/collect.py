"""Todas las fases del frontend para una fuente."""

from __future__ import annotations

from compiler.lexer import source_reader
from compiler.lexer.lexer import Lexer
from compiler.parse.parser import Parser
from typing import Any, Dict
from .diagnostics import _diag
from .link import _link_info
from .symbols import _scopes, _symbols
from .tokens import _tokens


def collect(source: str, *, path: str = "<buffer>") -> Dict[str, Any]:
    """Todas las fases de ``source``, hasta donde el programa deje llegar.

    ``path`` ancla la resolución de librerías; no hace falta que exista en
    disco (un buffer sin guardar es el caso normal de un visualizador).
    """
    from compiler.linker import nueva_compilacion
    nueva_compilacion()     # la caché del linker es de ESTA recolección
    payload: Dict[str, Any] = {
        "source": source,
        "path": path,
        "diagnostics": [],
        "phases": {},
    }
    fases = payload["phases"]

    def fallo(nombre: str, motivo: str) -> None:
        fases[nombre] = {"ok": False, "reason": motivo}

    # --- léxico ---------------------------------------------------------- #
    text = source_reader.from_text(source)
    lexer = Lexer(text, file=path)
    tokens = lexer.tokenize()
    payload["diagnostics"] += [_diag(e, "lexer") for e in lexer.errors]
    fases["tokens"] = {"ok": True, "tokens": _tokens(tokens)}

    # --- parser / AST ---------------------------------------------------- #
    from compiler.syntax.ast_json import to_dict

    parser = Parser(tokens)
    program = parser.parse()
    payload["diagnostics"] += [_diag(e, "parser") for e in parser.ctx.errors]
    fases["ast"] = {"ok": True, "tree": to_dict(program)}

    # --- AST-tipado ------------------------------------------------------ #
    from compiler.parse.typed_ast import resolve_types

    resolve_types(program)

    # --- semántica ------------------------------------------------------- #
    from compiler.sema import analyze

    # 'libraries' lo rellena la Semántica con las unidades que resolvió
    libraries: Dict[str, Any] = {}
    table, sem_errors = analyze(program, source_path=path, libraries=libraries)
    payload["diagnostics"] += [_diag(e, "semantic") for e in sem_errors]
    # después de la Semántica: es ella quien anota el 'restype'
    fases["typed_ast"] = {"ok": True, "tree": to_dict(program)}

    from compiler.syntax.symbols_uml import symbol_table_to_mermaid
    fases["symbols"] = {
        "ok": True,
        "mermaid": symbol_table_to_mermaid(table),
        "scopes": _scopes(table),
        "symbols": _symbols(table),
    }

    # --- HIR ------------------------------------------------------------- #
    # sin HIR si algo detiene la compilación: nunca uno a medias
    from compiler.errors.error import blocks

    if blocks(parser.ctx.errors) or blocks(sem_errors) or blocks(lexer.errors):
        motivo = ("el HIR solo se emite con el programa libre de errores: la "
                  "frontera hacia los backends no se cruza con un programa "
                  "inválido")
        fallo("hir", motivo)
        fallo("link", motivo)
        return payload

    try:
        from compiler.hir.emmit_IR import build_module, module_to_text, serialize
        from compiler.hir.pretty import format_type, pretty
        from compiler.hir.stubs import load_hir_pb2
    except Exception as exc:  # noqa: BLE001 - se informa con su causa
        # que el emisor no cargue es un fallo interno: se dice con su causa
        fallo("hir", "fallo interno: no se pudo cargar el emisor del HIR "
                     f"({type(exc).__name__}: {exc})")
        fallo("link", "sin HIR no hay unidades que ligar")
        return payload

    pb = load_hir_pb2()
    module, hir_errors = build_module(program, table, source_file=path,
                                      libraries=libraries)
    payload["diagnostics"] += [_diag(e, "hir") for e in hir_errors]
    if hir_errors:
        fallo("hir", "el emisor rechazó el programa")
        fallo("link", "sin HIR no hay unidades que ligar")
        return payload

    # la vista legible (el programa) y el texto del protobuf (el formato)
    fases["hir"] = {"ok": True, "pretty": pretty(module),
                    "text": module_to_text(module)}

    payload["phir"] = serialize(module)
    # las unidades importadas viajan con el módulo principal (cada una con su
    # '.phir'): sin ellas el target web no puede enlazar
    from ..pipeline import build_library_units
    unidades, _ = build_library_units(libraries, {})
    payload["units"] = {alias: datos[0] for alias, datos in unidades.items()}

    # --- enlace ---------------------------------------------------------- #
    fases["link"] = _link_info(pb, module, unidades)
    return payload
