"""Tipos resueltos de suriaX (``Type``), a los que se resuelve cada ``TypeExpr`` escrito.

Un tipo nominal se resuelve solo hasta su nombre; enlazarlo con su
declaración es trabajo de la semántica.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto
from typing import Optional, Tuple


class TypeKind(Enum):
    VOID = auto()
    BOOL = auto()
    INT = auto()
    FLOAT = auto()
    CHAR = auto()
    STR = auto()
    POINTER = auto()    # 'inner' = tipo apuntado
    NULLABLE = auto()   # 'inner' = tipo envuelto
    NOMINAL = auto()     # 'name'  = nombre del tipo definido por el usuario
    META = auto()        # 'type': el tipo de un TIPO (ver META_TYPE)
    ERROR = auto()       # 'error T' (inner) o 'error' solo (inner None): union T-o-error
    SELF = auto()        # placeholder 'self' en la firma de un trait (ver SELF_TYPE)
    BYTE = auto()        # 'byte': entero SIN signo de 8 bits (0..255)
    FUNCTION = auto()    # 'fn(A, B) -> R': 'args' = parametros, 'inner' = retorno


@dataclass(slots=True, frozen=True)
class Type:
    """Tipo resuelto, hashable e inmutable (los primitivos son singletons).

    - ``mut`` (solo ``POINTER``): ``ptr mutable T`` frente a ``ptr T``;
      participa de la igualdad.
    - ``args`` (``NOMINAL``): los argumentos de tipo de un genérico
      (``Vector<int>``); participan de la igualdad.
    - ``FUNCTION``: ``args`` son los parámetros e ``inner`` el retorno. Quien
      reconstruya un tipo por partes debe conservar ``args``.
    """

    kind: TypeKind
    name: Optional[str] = None
    inner: Optional["Type"] = None
    mut: bool = False
    args: Tuple["Type", ...] = ()

    def __repr__(self) -> str:
        """El tipo como se escribe en el lenguaje (``C ptr mutable``): el texto de diagnósticos y volcados."""
        if self.kind is TypeKind.FUNCTION:
            params = ", ".join(repr(a) for a in self.args)
            return f"fn({params}) -> {self.inner!r}"
        if self.kind is TypeKind.POINTER:
            return f"{_parenthesized(self.inner)} ptr mutable" if self.mut \
                else f"{_parenthesized(self.inner)} ptr"
        if self.kind is TypeKind.NULLABLE:
            return f"{_parenthesized(self.inner)}?"
        if self.kind is TypeKind.NOMINAL:
            if self.args:
                return f"{self.name}<{', '.join(repr(a) for a in self.args)}>"
            return f"{self.name}"
        if self.kind is TypeKind.ERROR:
            return f"error {_parenthesized(self.inner)}" \
                if self.inner is not None else "error"
        if self.kind is TypeKind.SELF:
            return "self"
        return self.kind.name.lower()


def _parenthesized(t: Optional[Type]) -> str:
    """``repr`` de ``t``, entre paréntesis si es un tipo función.

    Un sufijo tras ``fn(int) -> int`` se pega al retorno, así que el tipo
    función envuelto se escribe ``(fn(int) -> int)?``.
    """
    if t is not None and t.kind is TypeKind.FUNCTION:
        return f"({t!r})"
    return repr(t)


PRIMITIVE_TYPES: dict[str, Type] = {
    "void": Type(TypeKind.VOID),
    "bool": Type(TypeKind.BOOL),
    "int": Type(TypeKind.INT),
    "float": Type(TypeKind.FLOAT),
    "char": Type(TypeKind.CHAR),
    "str": Type(TypeKind.STR),
    "byte": Type(TypeKind.BYTE),
}

#: El metatipo: el tipo de un tipo usado como valor (``const type int8;``,
#: ``fn f() -> type``).
META_TYPE: Type = Type(TypeKind.META)

#: El placeholder ``self`` de un prototipo de trait: la semántica lo sustituye
#: por el tipo que hace ``@impl``. No es usable como valor.
SELF_TYPE: Type = Type(TypeKind.SELF)

LITERAL_TYPES: dict[str, Type] = {
    "int": PRIMITIVE_TYPES["int"],
    "float": PRIMITIVE_TYPES["float"],
    "str": PRIMITIVE_TYPES["str"],
    "char": PRIMITIVE_TYPES["char"],
    "bool": PRIMITIVE_TYPES["bool"],
    # 'null' no tiene tipo propio: lo unifica la semántica con su nullable
}


def pointer_of(inner: Type, *, mut: bool = False) -> Type:
    return Type(TypeKind.POINTER, inner=inner, mut=mut)


def nullable_of(inner: Type) -> Type:
    return Type(TypeKind.NULLABLE, inner=inner)


def nominal(name: str, args: Tuple[Type, ...] = ()) -> Type:
    """Tipo nominal, opcionalmente con ARGUMENTOS DE TIPO (``Vector<int>``)."""
    return Type(TypeKind.NOMINAL, name=name, args=args)


def error_of(inner: Optional[Type]) -> Type:
    """``error T`` (inner) o ``error`` a secas (inner ``None``)."""
    return Type(TypeKind.ERROR, inner=inner)


def function_of(params: Tuple[Type, ...], ret: Type) -> Type:
    """``fn(params) -> ret``: el tipo de una funcion usada como VALOR."""
    return Type(TypeKind.FUNCTION, inner=ret, args=tuple(params))


def is_function(t: Optional[Type]) -> bool:
    """¿``t`` es un tipo funcion (sin envolver)?"""
    return t is not None and t.kind is TypeKind.FUNCTION


def unwrap(t: Optional[Type], *kinds: TypeKind,
           keep_bare: bool = False) -> Optional[Type]:
    """``t`` sin las capas de afuera cuyo ``kind`` está en ``kinds`` (``T?``, ``error T``, ``T ptr``).

    Un envoltorio vacío (``error`` a secas) da ``None``; con ``keep_bare`` se
    devuelve el envoltorio mismo.
    """
    while t is not None and t.kind in kinds:
        if keep_bare and t.inner is None:
            break
        t = t.inner
    return t


def core_nominal_name(t: Optional[Type]) -> Optional[str]:
    """El nombre del nominal bajo ``ptr`` y ``?`` (``Caja ptr?`` -> ``Caja``), o ``None``.

    Es la identidad de dueño de hooks y dunders: ``__free__(T ptr)`` es de ``T``.
    """
    t = unwrap(t, TypeKind.POINTER, TypeKind.NULLABLE)
    return t.name if t is not None and t.kind is TypeKind.NOMINAL else None


def is_meta(t: Optional[Type]) -> bool:
    """¿``t`` es el metatipo ``type``?"""
    return t is not None and t.kind is TypeKind.META


__all__ = [
    "TypeKind",
    "unwrap",
    "core_nominal_name",
    "Type",
    "PRIMITIVE_TYPES",
    "LITERAL_TYPES",
    "META_TYPE",
    "SELF_TYPE",
    "pointer_of",
    "nullable_of",
    "nominal",
    "error_of",
    "function_of",
    "is_function",
    "is_meta",
]
