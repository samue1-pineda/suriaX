"""Rutas de valores (a.b.c) y salidas de un bloque."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from typing import List, Optional
from .state import _Fin, _Muertos


def _path(expr) -> Optional[str]:
    """La ruta estatica de ``expr`` (``o.it.v``) o ``None`` si no es una cadena
    pura de campo (contiene indexado, deref dinamico, una llamada, etc.)."""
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
    """El ``(motivo, línea)`` si ``path`` —o algún ANCESTRO suyo— dejó de ser
    utilizable (soltar ``o`` invalida ``o.it``; soltar ``o.it`` invalida
    ``o.it.v``). Nunca al revés: soltar ``o.it`` NO invalida el padre ``o``
    (conservador)."""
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
    """¿El bloque termina SALIENDO (``return`` o ``throw``)? Entonces lo que
    movio no llega a la sentencia siguiente: por ese camino no hay siguiente.

    Sin esto, ``if (b) { throw r; }; usa(r);`` era SEM004: la union
    conservadora del ``if`` sumaba el ``move`` de una rama que no continua.
    (``break``/``continue`` no cuentan: su camino sigue despues del bucle.)
    """
    return bool(statements) and isinstance(
        statements[-1], (ast.ReturnStmt, ast.ThrowStmt))


def _revive(muertos: _Muertos, base: str) -> None:
    """Un binding/valor NUEVO en ``base`` lo revive junto con sus descendientes
    (reasignar ``o`` revive ``o.it``; reasignar ``o.it`` revive ``o.it.v``)."""
    muertos.pop(base, None)
    dead = [k for k in muertos if k.startswith(base + ".")]
    for key in dead:
        del muertos[key]
