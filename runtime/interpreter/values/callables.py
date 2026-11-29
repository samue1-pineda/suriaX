"""Valores invocables: funciones y lambdas."""

from __future__ import annotations

from typing import Any


class FunctionValue:
    """Una funcion con nombre usada como VALOR (``var fn(int) -> int g = doble``).

    No captura nada: es la declaracion y la unidad cuyos globales ve, y nada
    mas. Por eso se copia libremente y no tiene destructor.

    ``==`` es IDENTIDAD de la funcion (la misma declaracion), no del objeto de
    Python: ``lib.f`` crea un ``FunctionValue`` nuevo cada vez que se evalua,
    y dos lecturas de la misma funcion tienen que ser iguales.
    """

    __slots__ = ("unit_alias", "decl", "display_name")

    def __init__(self, unit_alias: str, decl: Any, *,
                 display_name: str = "") -> None:
        self.unit_alias = unit_alias
        self.decl = decl  # message FunctionDecl
        # como se ESCRIBE: el nombre declarado, o 'Tipo.metodo' para un
        # metodo (dos tipos pueden tener un metodo con el mismo nombre)
        self.display_name = display_name or decl.name

    def __eq__(self, other: object) -> bool:
        return isinstance(other, FunctionValue) and other.decl is self.decl

    def __hash__(self) -> int:
        return id(self.decl)

    def __repr__(self) -> str:
        return f"<fn {self.display_name}>"


class LambdaValue:
    """Una ``lambda`` evaluada: su cuerpo y el MARCO donde se escribio.

    A diferencia de :class:`FunctionValue`, lee su entorno: los locales y
    parametros de quien la escribio (sus capturas) se resuelven subiendo por
    ``frame``, el mismo marco vivo, sin copiarlos. Es seguro porque no escapa
    (lo garantiza la Semantica): solo existe como argumento de una llamada, y
    muere antes de que esa llamada termine, cuando ``frame`` sigue vivo.

    ``unit`` es la unidad donde se escribio: los tipos de su cuerpo son
    indices en el pool de ESA unidad, aunque la llame una libreria
    (``Vector.filter``).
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
