"""Enums: su namespace, el constructor de una variante, sus items y sus valores."""

from __future__ import annotations

from typing import Any, Dict


class EnumNamespace:
    """El NOMBRE de un enum usado como valor (``Estado.Activo``): expone sus
    items (enteros auto-numerados estilo C, calculados por el loader) y, si el
    enum es un tipo SUMA, los constructores de sus variantes con payload."""

    __slots__ = ("name", "items")

    def __init__(self, name: str, items: Dict[str, Any]) -> None:
        self.name = name
        self.items = items

    def __repr__(self) -> str:
        return f"<enum {self.name}>"


class VariantCtor:
    """El CONSTRUCTOR de una variante con payload (``Nodo.Literal``).

    Se invoca como cualquier otra cosa invocable y produce un
    :class:`EnumValue`. Existe como valor propio —en vez de que el intérprete
    reconozca la forma ``Enum.Variante(...)`` en el árbol— porque la variante
    también se nombra PELADA (``Literal(5)``), y entonces no hay ninguna forma
    sintáctica que reconocer: hay un nombre que resuelve a algo invocable.
    """

    __slots__ = ("enum_name", "variant", "arity")

    def __init__(self, enum_name: str, variant: str, arity: int) -> None:
        self.enum_name = enum_name
        self.variant = variant
        self.arity = arity

    def __repr__(self) -> str:
        return f"<variante {self.enum_name}.{self.variant}/{self.arity}>"


class EnumItem(int):
    """Un item de un enum SIN datos (estilo C): un entero que sabe de qué enum
    es y cómo se llama.

    Sigue siendo un ``int`` para todo lo demás (comparar, ordenar, el hash
    splitmix64 que comparte con la VM, ``cast<int>``, guardarlo en un bloque):
    solo cambia lo que el entero solo no podía decir. Dentro de un genérico
    (``f"{x}"`` con ``x: T``) el tipo estático es ``T`` y no nombra el enum,
    así que el texto lo decide el VALOR (A08): ``VERDE`` y no ``1``.

    Sin ``__slots__``: Python no admite slots no vacíos en una subclase de
    ``int``. La aritmética devuelve un ``int`` llano, que es lo correcto (un
    ``ROJO + 1`` ya no es un item).
    """

    def __new__(cls, value: int, enum_of: str, variant: str) -> "EnumItem":
        item = super().__new__(cls, value)
        # 'enum_of' y no 'enum_name' a proposito: lo que despacha un hook por
        # 'getattr(valor, "enum_name")' (print con 'T: Print', '__hash__')
        # no debe tomar un item estilo C por un tipo con hooks (no puede
        # declararlos: SEM006).
        item.enum_of = enum_of
        item.variant = variant
        return item

    # 'repr' y 'str' siguen siendo los del entero: una traza o un 'cast<str>'
    # que antes escribían '1' no cambian por llevar el nombre.
    __repr__ = int.__repr__
    __str__ = int.__repr__


class EnumValue:
    """El valor de un enum SUMA: qué variante es, y lo que lleva.

    Los campos son :class:`Cell` como los de un struct, así que el payload
    participa del mismo modelo de memoria que todo lo demás (una variante que
    lleva un puntero lo comparte igual que un campo).

    Una variante SIN datos de un enum suma (``Forma.Punto``) también es un
    ``EnumValue``, con ``fields`` vacío: es un valor DEL ENUM como sus
    hermanas, y lo que despacha por el tipo del valor (``__eq__``,
    ``__hash__``, ``__cmp__``, ``&v[i]`` de ``Vector.at``, un f-string en un
    genérico) la reconoce. Antes era un entero y lo perdía (A10, A10b, A02).
    El loader crea UNA por variante; sin campos, no hay nada que copiar.
    """

    __slots__ = ("enum_name", "variant", "fields")

    def __init__(self, enum_name: str, variant: str, fields: list) -> None:
        self.enum_name = enum_name
        self.variant = variant
        self.fields = fields

    def __repr__(self) -> str:
        return f"{self.variant}({', '.join(repr(f) for f in self.fields)})"


# Nombres que archivos anteriores de este paquete usan al ejecutar y que
# no podían importar al cargar sin formar un ciclo: se los da este archivo.
from . import structs as _structs_module  # noqa: E402
_structs_module.EnumValue = EnumValue
