"""Registros de datos de la resolución (el marco de una lambda, una posición)."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from typing import List


class _LambdaFrame:
    """Una lambda cuyo cuerpo se esta resolviendo.

    ``sid`` es el scope de la lambda (el de sus parametros): todo lo que el
    cuerpo resuelve en un scope ANTERIOR que no es el global es del entorno,
    una CAPTURA. Los scopes se numeran al crearse, y los del cuerpo nacen
    despues que el de la lambda, asi que la comparacion es un entero."""

    __slots__ = ("node", "sid", "captures")

    def __init__(self, node: ast.Lambda, sid: int) -> None:
        self.node = node
        self.sid = sid
        self.captures: List[str] = []


class _Where:
    """Una posicion sin nodo (``ln``/``col``), para anotar lo que pide una
    anotacion de tipo: ``TypeBinder`` da la posicion, no el nodo."""
    __slots__ = ("ln", "col")

    def __init__(self, ln: int, col: int) -> None:
        self.ln = ln
        self.col = col
