"""Registros de datos de la resolución (el marco de una lambda, una posición)."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from typing import List


class _LambdaFrame:
    """Una lambda cuyo cuerpo se está resolviendo.

    ``sid`` es el scope de sus parámetros: lo que el cuerpo resuelve en un
    scope de número menor, que no sea el global, es una captura.
    """

    __slots__ = ("node", "sid", "captures")

    def __init__(self, node: ast.Lambda, sid: int) -> None:
        self.node = node
        self.sid = sid
        self.captures: List[str] = []


class _Where:
    """Una posición sin nodo: ``TypeBinder`` da la posición, no el nodo."""
    __slots__ = ("ln", "col")

    def __init__(self, ln: int, col: int) -> None:
        self.ln = ln
        self.col = col
