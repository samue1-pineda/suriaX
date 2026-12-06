"""Buscar un tipo por su nombre escrito o canónico."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Dict, Optional, Tuple
from ..symbol_table import Scope, Symbol, SymbolKind


#: los SymbolKind que nombran un tipo utilizable en una anotación
_TYPE_KINDS = frozenset({SymbolKind.STRUCT, SymbolKind.ENUM, SymbolKind.TYPE})


class TypeLookup(Enum):
    """Resultado de :func:`lookup_type_path`: por qué falló, no solo si falló."""
    OK = auto()
    NOT_FOUND = auto()    # el nombre (o la raíz del camino) no existe
    NO_MEMBER = auto()    # el módulo existe pero no publica ese miembro
    NOT_A_TYPE = auto()   # el miembro existe pero no nombra un tipo
    OPAQUE = auto()       # viene de una librería que no se pudo cargar


@dataclass(slots=True, frozen=True)
class TypeLookupResult:
    """El estado de la búsqueda y, si falló, qué parte y qué había."""

    status: TypeLookup
    symbol: Optional[Symbol] = None
    owner: str = ""      # prefijo que sí resolvió ('dt' en 'dt.uint8')
    missing: str = ""    # componente que falló ('uint8')
    available: Tuple[str, ...] = field(default=())  # tipos que el owner sí publica


def resolve_nominal(name: str, scope: Scope) -> Optional[Symbol]:
    """Busca el nombre simple ``name`` en el namespace de tipos.

    Para los calificados (``dt.int8``), :func:`lookup_type_path`.
    """
    return scope.resolve_type(name)


def lookup_type_path(name: str, scope: Scope) -> TypeLookupResult:
    """Resuelve un nombre de tipo, simple (``Punto``) o calificado (``dt.int8``).

    La raíz de uno calificado se busca en el namespace de valores (un
    módulo importado es un valor) y el resto en ``Symbol.members``.
    """
    if "." not in name:
        symbol = scope.resolve_type(name)
        if symbol is None:
            return TypeLookupResult(TypeLookup.NOT_FOUND, missing=name)
        return TypeLookupResult(TypeLookup.OK, symbol)

    parts = name.split(".")
    current = scope.resolve_value(parts[0])
    if current is None:
        return TypeLookupResult(TypeLookup.NOT_FOUND, missing=parts[0])

    for i, part in enumerate(parts[1:], 1):
        members = current.members
        if members is None:
            if current.kind is SymbolKind.IMPORT:
                # la librería no cargó y ya se reportó: no encadenar errores
                return TypeLookupResult(TypeLookup.OPAQUE)
            return TypeLookupResult(
                TypeLookup.NO_MEMBER, owner=".".join(parts[:i]), missing=part,
            )
        nxt = members.get(part)
        if nxt is None:
            return TypeLookupResult(
                TypeLookup.NO_MEMBER, owner=".".join(parts[:i]), missing=part,
                available=_equality._type_names(members),
            )
        current = nxt

    if current.kind not in _TYPE_KINDS:
        return TypeLookupResult(TypeLookup.NOT_A_TYPE, current,
                                owner=".".join(parts[:-1]), missing=parts[-1])
    return TypeLookupResult(TypeLookup.OK, current)


def resolve_canonical(name: str, scope: Scope) -> Optional[Symbol]:
    """El Symbol del tipo cuyo nombre canónico es ``name``.

    Para preguntas internas sobre tipos ya resueltos, que pueden venir de
    una librería importada con otro alias. Lo que escribe el usuario se
    resuelve con :func:`lookup_type_path`.
    """
    symbol = scope.resolve_type(name)
    if symbol is not None:
        return symbol
    result = lookup_type_path(name, scope)
    if result.status is TypeLookup.OK:
        return result.symbol
    if "." not in name:
        return None
    vistos: set = set()
    actual: Optional[Scope] = scope
    while actual is not None:
        for sym in actual.values.values():
            if sym.kind is SymbolKind.IMPORT and sym.members:
                hallado = _type_by_canonical(sym.members, name, vistos)
                if hallado is not None:
                    return hallado
        actual = actual.parent
    return None


def _type_by_canonical(members: Dict[str, Symbol], name: str,
                       vistos: set) -> Optional[Symbol]:
    """Busca en los exports de una librería (y de sus submódulos)."""
    for m in members.values():
        if id(m) in vistos:
            continue
        vistos.add(id(m))
        if m.kind in _TYPE_KINDS and m.type_name == name:
            return m
        if m.kind is SymbolKind.IMPORT and m.members:
            hallado = _type_by_canonical(m.members, name, vistos)
            if hallado is not None:
                return hallado
    return None


from . import equality as _equality  # noqa: E402  (al final: el ciclo se cierra con el módulo ya completo)
