"""Valores invocables: funciones y lambdas."""

from __future__ import annotations

from typing import Any


class FunctionValue:
    """Una función con nombre usada como valor (``var fn(int) -> int g = doble``).

    No captura nada. ``==`` compara la declaración, no el objeto de Python:
    ``lib.f`` crea uno nuevo cada vez que se evalúa.
    """

    __slots__ = ("unit_alias", "decl", "display_name")

    def __init__(self, unit_alias: str, decl: Any, *,
                 display_name: str = "") -> None:
        self.unit_alias = unit_alias
        self.decl = decl  # message FunctionDecl
        # 'Tipo.metodo' para un método: dos tipos pueden tener uno homónimo
        self.display_name = display_name or decl.name

    def __eq__(self, other: object) -> bool:
        return isinstance(other, FunctionValue) and other.decl is self.decl

    def __hash__(self) -> int:
        return id(self.decl)

    def __repr__(self) -> str:
        return f"<fn {self.display_name}>"


class LambdaValue:
    """Una ``lambda`` evaluada: su cuerpo, el marco donde se escribió y la unidad de sus tipos.

    Sus capturas se leen subiendo por ``frame`` sin copiarlas: la Semántica
    garantiza que la lambda no escapa de la llamada que la recibe.
    """

    __slots__ = ("unit", "node", "frame", "ln", "col")

    def __init__(self, unit: Any, node: Any, frame: Any, ln: int, col: int) -> None:
        self.unit = unit
        self.node = node    # message LambdaExpr
        self.frame = frame
        self.ln = ln
        self.col = col

    @property
    def name(self) -> str:
        """Como se nombra en una traza o en la pila del depurador."""
        return f"lambda@{self.ln}:{self.col}"

    def __repr__(self) -> str:
        return f"<lambda {self.ln}:{self.col}>"
