"""Lo que el depurador enseña: marcos y variables (con sus hijos)."""

from __future__ import annotations

from typing import Any, List
from ..memory.block import Block
from ..memory.pointer import CellState, Pointer
from ..values import EnumValue, StructValue, format_value
from .kinds import DUENA, LIBERADA, MOVIDA, PRESTADA


class Marco:
    """Una llamada en curso: qué función, de qué unidad y por dónde va."""

    __slots__ = ("unidad", "nombre", "raiz", "frame", "linea", "columna")

    def __init__(self, unidad, nombre: str, raiz) -> None:
        self.unidad = unidad
        self.nombre = nombre
        #: el marco de la función (parámetros y locales del cuerpo)
        self.raiz = raiz
        #: el marco del bloque que se está ejecutando AHORA: lo que hay a la
        #: vista son sus nombres y los de sus padres hasta ``raiz``.
        self.frame = raiz
        self.linea = 0
        self.columna = 0


class Variable:
    """Un nombre a la vista, con su valor escrito y su estado de propiedad."""

    __slots__ = ("nombre", "valor", "propiedad", "contenido")

    def __init__(self, nombre: str, valor: str, propiedad: str, contenido: Any) -> None:
        self.nombre = nombre
        self.valor = valor
        self.propiedad = propiedad
        #: el valor de verdad, para desplegarlo (``hijos``); None si no tiene
        #: nada dentro o si ya no se puede leer.
        self.contenido = contenido


def _variable_from_cell(nombre: str, celda) -> Variable:
    estado = celda.state
    if estado is CellState.MOVED:
        return Variable(nombre, "(movida)", MOVIDA, None)
    if estado is CellState.FREED:
        return Variable(nombre, "(liberada)", LIBERADA, None)
    valor = celda.value
    propiedad = PRESTADA if isinstance(valor, Pointer) else DUENA
    return Variable(nombre, format_value(valor), propiedad,
                    valor if _has_children(valor) else None)


def _has_children(valor: Any) -> bool:
    if isinstance(valor, StructValue):
        return bool(valor.fields)
    if isinstance(valor, EnumValue):
        return bool(valor.fields)
    return isinstance(valor, (Pointer, Block))


def hijos(valor: Any) -> List[Variable]:
    """Lo que hay DENTRO de un valor: los campos de un struct, los datos de
    una variante, las celdas de un bloque o aquello a lo que apunta un
    puntero. Cada uno con su propio estado: un campo se puede mover solo."""
    if isinstance(valor, StructValue):
        return [_variable_from_cell(nombre, celda) for nombre, celda in valor.fields.items()]
    if isinstance(valor, EnumValue):
        return [Variable(str(i), format_value(dato), DUENA,
                         dato if _has_children(dato) else None)
                for i, dato in enumerate(valor.fields)]
    if isinstance(valor, Pointer):
        return [_variable_from_cell("*", valor.cell)]
    if isinstance(valor, Block):
        return [_variable_from_cell(f"[{i}]", celda) for i, celda in enumerate(valor.cells)]
    return []


def _is_data(valor: Any) -> bool:
    from ..values import EnumNamespace, FunctionValue, Namespace, TypeValue, VariantCtor
    return not isinstance(valor, (FunctionValue, Namespace, TypeValue,
                                  EnumNamespace, VariantCtor))
