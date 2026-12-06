"""Enums: su namespace, el constructor de una variante, sus items y sus valores."""

from __future__ import annotations

from typing import Any, Dict


class EnumNamespace:
    """El nombre de un enum usado como valor (``Estado.Activo``): sus items y constructores de variantes."""

    __slots__ = ("name", "items")

    def __init__(self, name: str, items: Dict[str, Any]) -> None:
        self.name = name
        self.items = items

    def __repr__(self) -> str:
        return f"<enum {self.name}>"


class VariantCtor:
    """El constructor de una variante con payload (``Nodo.Literal``); invocarlo da un :class:`EnumValue`.

    Es un valor y no una forma sintáctica porque la variante también se nombra
    pelada (``Literal(5)``).
    """

    __slots__ = ("enum_name", "variant", "arity")

    def __init__(self, enum_name: str, variant: str, arity: int) -> None:
        self.enum_name = enum_name
        self.variant = variant
        self.arity = arity

    def __repr__(self) -> str:
        return f"<variante {self.enum_name}.{self.variant}/{self.arity}>"


class EnumItem(int):
    """Un item de un enum sin datos (estilo C): un ``int`` que sabe de qué enum es y cómo se llama.

    Sin ``__slots__``: Python no los admite no vacíos en una subclase de
    ``int``. La aritmética devuelve un ``int`` llano.
    """

    def __new__(cls, value: int, enum_of: str, variant: str) -> "EnumItem":
        item = super().__new__(cls, value)
        # 'enum_of' y no 'enum_name': lo que despacha hooks por
        # getattr(valor, "enum_name") no debe tomarlo por un tipo con hooks
        # (un enum estilo C no puede declararlos: SEM006)
        item.enum_of = enum_of
        item.variant = variant
        return item

    # una traza o un 'cast<str>' siguen escribiendo el entero
    __repr__ = int.__repr__
    __str__ = int.__repr__


class EnumValue:
    """El valor de un enum suma: su variante y el payload, en :class:`Cell` como un struct.

    Una variante sin datos (``Forma.Punto``) también lo es, con ``fields``
    vacío; el loader crea una sola por variante.
    """

    __slots__ = ("enum_name", "variant", "fields")

    def __init__(self, enum_name: str, variant: str, fields: list) -> None:
        self.enum_name = enum_name
        self.variant = variant
        self.fields = fields

    def __repr__(self) -> str:
        return f"{self.variant}({', '.join(repr(f) for f in self.fields)})"


# 'structs' usa EnumValue al ejecutar y no puede importarlo sin un ciclo
from . import structs as _structs_module  # noqa: E402
_structs_module.EnumValue = EnumValue
