"""Rutas de valores (a.b.c) y salidas de un bloque."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from typing import List, Optional
from .state import _Fin, _Muertos


def _path(expr) -> Optional[str]:
    """La ruta estática de ``expr`` (``o.it.v``), o ``None`` si no es una
    cadena pura de campos."""
    parts: List[str] = []
    node = expr
    while True:
        if isinstance(node, ast.Identifier):
            parts.append(node.name)
            parts.reverse()
            return ".".join(parts)
        if isinstance(node, ast.MemberAccess):
            parts.append(node.member)
            node = node.obj
            continue
        return None


def _ancestor_end(muertos: _Muertos, path: str) -> Optional[_Fin]:
    """El ``(motivo, línea)`` si ``path`` o algún ancestro suyo dejó de ser
    utilizable. Soltar ``o.it`` no invalida al padre ``o``."""
    prefix = path
    while True:
        fin = muertos.get(prefix)
        if fin is not None:
            return fin
        cut = prefix.rfind(".")
        if cut == -1:
            return None
        prefix = prefix[:cut]


def _exits(statements) -> bool:
    """¿El bloque termina con ``return`` o ``throw``? Lo que movió no llega
    a la sentencia siguiente (``break``/``continue`` sí siguen)."""
    return bool(statements) and isinstance(
        statements[-1], (ast.ReturnStmt, ast.ThrowStmt))


def _revive(muertos: _Muertos, base: str) -> None:
    """Un binding o valor nuevo en ``base`` lo revive con sus descendientes."""
    muertos.pop(base, None)
    dead = [k for k in muertos if k.startswith(base + ".")]
    for key in dead:
        del muertos[key]
