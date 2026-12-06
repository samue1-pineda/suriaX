"""Structs y la copia al ligar un valor (copy_on_bind)."""

from __future__ import annotations

from typing import Any, Dict
from ..memory.pointer import Cell


class StructValue:
    """Instancia de un struct: sus campos son celdas, así ``&p.x`` tiene destino."""

    __slots__ = ("type_name", "fields")

    def __init__(self, type_name: str, fields: Dict[str, Cell]) -> None:
        self.type_name = type_name
        self.fields = fields

    def __repr__(self) -> str:
        # la forma del lenguaje ('P{x: 3, s: "hi"}'); sin el tipo de cada
        # campo un 'char' sale con comillas dobles ('_texto' sí lo sabe)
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
    return _formatting.format_value(value)


def copy_on_bind(value: Any) -> Any:
    """El valor que se liga a un nombre nuevo, con semántica de valor.

    Un struct o un enum con payload se copian con celdas nuevas (profunda en
    los campos, superficial en los ``ptr``); lo demás se devuelve tal cual.
    """
    if isinstance(value, StructValue):
        return StructValue(
            value.type_name,
            {name: Cell(_copy_field(cell.value), name=name)
             for name, cell in value.fields.items()},
        )
    if isinstance(value, _enums.EnumValue) and value.fields:
        return _enums.EnumValue(value.enum_name, value.variant,
                         [Cell(_copy_field(c.value), name=c.name)
                          for c in value.fields])
    return value


def _copy_field(value: Any) -> Any:
    """La copia de lo que guarda un campo: un bloque en un campo es del struct y se copia entero."""
    from ..memory.block import Block
    if isinstance(value, Block):
        copia = Block(len(value.cells))
        for origen, destino in zip(value.cells, copia.cells):
            destino.value = copy_on_bind(origen.value)
            destino.state = origen.state
        return copia
    return copy_on_bind(value)


from . import enums as _enums  # noqa: E402  (al final: el ciclo se cierra con el módulo ya completo)
from . import formatting as _formatting  # noqa: E402
