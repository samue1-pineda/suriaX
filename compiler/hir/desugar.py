"""Vista de desugaring (``--emit-stage desugar``): el HIR legible con el azúcar que lo produjo.

Recoge del árbol la marca ``azucar`` que dejan el parser y la Semántica en
los nodos que fabrican (no viaja en el HIR) y la imprime sobre
``pretty.write_pretty``, citando la línea del fuente de cada sentencia.
"""

from __future__ import annotations

import io
from typing import List, Optional, Tuple

from compiler.syntax import ast_nodes as ast
from compiler.syntax.ast_walk import walk

#: nodo del AST -> su caso en el 'oneof node' del HIR
_HIR_NODE = {
    ast.Assignment: "assignment",
    ast.Block: "block",
    ast.VarDecl: "var_decl",
    ast.MemberAccess: "member",
    ast.CastExpr: "cast_expr",
    ast.MoveExpr: "move_expr",
}


def sugar_marks(program: ast.Program) -> dict:
    """``(ln, col, nodo del HIR) -> azúcar`` de todo nodo que salió de uno."""
    marcas = {}
    for nodo in walk(program):
        azucar = getattr(nodo, "azucar", "")
        clave = _HIR_NODE.get(nodo.__class__)
        if azucar and clave is not None:
            marcas[(nodo.ln, nodo.col, clave)] = azucar
    return marcas


def render(program: ast.Program, table, *, source_file: str = "",
           source: Optional[str] = None) -> Tuple[Optional[str], List]:
    """``(texto, [])`` o ``(None, errores)`` si el HIR no se pudo construir.

    El programa tiene que haber pasado la Semántica sin errores."""
    from .emmit_IR import build_module
    from .pretty import write_pretty

    module, errores = build_module(program, table, source_file=source_file)
    if module is None:
        return None, errores
    marcas = sugar_marks(program)
    lineas = source.splitlines() if source is not None else []
    salida = io.StringIO()
    salida.write(f"=== desugaring: {len(marcas)} construccion(es) de azucar ===\n")
    for (ln, _col, _nodo), azucar in sorted(marcas.items()):
        salida.write(f"  linea {ln}: {azucar}\n")
    salida.write("\n")
    write_pretty(module, salida, marcas=marcas, lineas=lineas)
    return salida.getvalue(), []


__all__ = ["sugar_marks", "render"]
