"""Orquestador de la fase Semántica: corre ``collect``, ``scope_resolver`` y ``memory_check``.

Las tres pasadas comparten un ``SemanticContext`` y acumulan los
diagnósticos en vez de lanzarlos. El diseño está en
``docs/source/internals/semantic.md``.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

try:
    from compiler.syntax import ast_nodes as ast
    from compiler.errors import SemanticError
except ImportError:  # pragma: no cover - ejecucion directa
    from compiler.syntax import ast_nodes as ast  # type: ignore
    import SemanticError  # type: ignore

from . import collect, memory_check, scope_resolver
from .context import SemanticContext
from .symbol_table import SymbolTable


def analyze(
    program: ast.Program,
    *,
    source_path: Optional[str] = None,
    config: Optional[dict] = None,
    notes: Optional[List] = None,
    libraries: Optional[dict] = None,
    unit: str = "",
) -> Tuple[SymbolTable, List]:
    """Analiza ``program`` y devuelve ``(tabla de símbolos, diagnósticos)``.

    ``source_path`` ancla la búsqueda de ``.libsrx`` y ``config`` aporta
    ``libraries.libsrx_paths``; sin ellos solo se buscan las rutas por
    defecto. ``notes`` y ``libraries``, si se pasan, reciben las NOTAS de la
    fase y las unidades ``.libsrx`` cargadas (alias -> ruta).

    ``unit`` es el alias del ``#export`` cuando se analiza una librería
    (``""`` para el programa principal): sus tipos nacen calificados
    (``a.Node``). Tiene que ser el mismo alias que usó el linker al cargarla.

    Nunca lanza: los diagnósticos van en la lista devuelta.
    """
    ctx = SemanticContext(SymbolTable(), source_path=source_path, config=config,
                          unit=unit)
    for pass_ in (collect, scope_resolver, memory_check):
        try:
            pass_.run(program, ctx)
        except RecursionError:
            # las pasadas recorren las expresiones recursivamente: miles de
            # niveles agotan la pila. Aquí ya se desenrolló, así que hay
            # margen para reportarlo y seguir con las pasadas restantes.
            ctx.error(SemanticError.ExpressionTooDeepError(
                f"construccion demasiado anidada para la pasada "
                f"'{pass_.__name__.rsplit('.', 1)[-1]}'",
                line=program.ln, column=program.col,
            ))
    if notes is not None:
        notes.extend(ctx.notes)
    if libraries is not None:
        libraries.update(ctx.loaded_libraries)
    return ctx.table, ctx.errors


__all__ = ["analyze"]
