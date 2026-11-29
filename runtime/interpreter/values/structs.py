"""Structs y la copia al ligar un valor (copy_on_bind)."""

from __future__ import annotations

from typing import Any, Dict
from ..memory.pointer import Cell


class StructValue:
    __slots__ = ("type_name", "fields")

    def __init__(self, type_name: str, fields: Dict[str, Cell]) -> None:
        self.type_name = type_name
        self.fields = fields

    def __repr__(self) -> str:
        # la forma del LENGUAJE ('P{x: 3, s: "hi"}'), no la de Python
        # ('P{x=3, s='hi'}'): es la que sale en una traza o en un 'throw' sin
        # atrapar. Sin el tipo de cada campo, un 'char' sale con comillas
        # dobles; un f-string usa '_texto', que sí lo sabe.
        inner = ", ".join(f"{k}: {_field_repr(c.value)}"
                          for k, c in self.fields.items())
        short = self.type_name.rsplit(".", 1)[-1]
        return f"{short}{{{inner}}}"


def _field_repr(value: Any) -> str:
    """Un campo dentro de la representación de un struct: una cadena entre
    comillas, lo demás como en un f-string."""
    if isinstance(value, str):
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"') \
            .replace("\n", "\\n").replace("\t", "\\t").replace("\r", "\\r") \
            .replace("\0", "\\0") + '"'
    return format_value(value)


def copy_on_bind(value: Any) -> Any:
    """El valor que se liga a un nombre nuevo, con semántica de VALOR.

    Un ``struct`` es un valor, no una referencia: el único tipo del lenguaje
    que refiere a otro sitio es ``ptr``. Sin esta copia, ``var Caja b = a;``
    dejaba a los dos nombres apuntando al MISMO ``StructValue``, así que
    ``b.v = 99`` cambiaba también ``a`` — y con eso la regla de punteros
    quedaba sin sentido: escribir por un ``ptr`` de solo lectura es
    ``SEM015``, pero bastaba pasar el struct por valor y mutarlo.

    La copia es **superficial en los punteros y profunda en los campos**: se
    crean celdas nuevas para cada campo (por eso mutar la copia no toca al
    original) pero un ``ptr`` guardado en un campo sigue apuntando a lo mismo,
    que es lo que significa un préstamo. Un enum con payload se copia igual
    (su payload también son celdas). Los demás valores del intérprete son
    inmutables (int, float, bool, str, char) o son referencias a propósito
    (punteros, bloques, namespaces): se devuelven tal cual.
    """
    if isinstance(value, StructValue):
        return StructValue(
            value.type_name,
            {name: Cell(_copy_field(cell.value), name=name)
             for name, cell in value.fields.items()},
        )
    if isinstance(value, EnumValue) and value.fields:
        # un enum con payload es un valor igual que un struct: su payload va
        # en celdas, y sin esta copia 'var Forma g = f;' compartia esas
        # celdas — cambiar el payload de 'g' (en un 'case') cambiaba 'f'
        return EnumValue(value.enum_name, value.variant,
                         [Cell(_copy_field(c.value), name=c.name)
                          for c in value.fields])
    return value


def _copy_field(value: Any) -> Any:
    """La copia de lo que guarda un CAMPO de un struct que se copia.

    Un bloque de ``mem`` en un campo (el almacenamiento de un ``Vector``) es
    DEL struct, como el buffer de un ``std::vector``: copiar el struct copia
    el bloque, celda a celda y en profundidad. Antes los dos structs
    compartían el mismo bloque y un ``push`` sobre la copia escribía en los
    datos del original. Un bloque ligado a una variable ``ptr`` NO pasa por
    aquí: ahí sí es un puntero, y copiarlo sería otra cosa."""
    from ..memory.block import Block
    if isinstance(value, Block):
        copia = Block(len(value.cells))
        for origen, destino in zip(value.cells, copia.cells):
            destino.value = copy_on_bind(origen.value)
            destino.state = origen.state
        return copia
    return copy_on_bind(value)
