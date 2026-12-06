"""Nombres que agrupan otros: un namespace y un tipo usado como valor."""

from __future__ import annotations



class Namespace:
    """Un módulo importado, ligado a su unidad HIR."""

    __slots__ = ("alias",)

    def __init__(self, alias: str) -> None:
        self.alias = alias

    def __repr__(self) -> str:
        return f"<module {self.alias}>"


class TypeValue:
    """Un valor del metatipo ``type`` (``const type int8;``)."""

    __slots__ = ("name",)

    def __init__(self, name: str) -> None:
        self.name = name

    def __repr__(self) -> str:
        return f"<type {self.name}>"
