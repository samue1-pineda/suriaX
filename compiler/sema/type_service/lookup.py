"""Buscar un tipo por su nombre escrito o canónico."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Dict, Optional, Tuple
from ..symbol_table import Scope, Symbol, SymbolKind


# los tres SymbolKind que nombran un TIPO utilizable en una anotacion.
# 'TYPE' es el tipo nominal opaco de una libreria ('const type int8;'): para
# el consumidor es indistinguible de un struct — de eso se trata.
_TYPE_KINDS = frozenset({SymbolKind.STRUCT, SymbolKind.ENUM, SymbolKind.TYPE})


class TypeLookup(Enum):
    """Resultado de :func:`lookup_type_path` (por que fallo, no solo si fallo)."""
    OK = auto()
    NOT_FOUND = auto()    # el nombre (o la raiz del camino) no existe
    NO_MEMBER = auto()    # el modulo existe pero no publica ese miembro
    NOT_A_TYPE = auto()   # el miembro existe pero no nombra un tipo
    OPAQUE = auto()       # viene de una libreria que no se pudo cargar


@dataclass(slots=True, frozen=True)
class TypeLookupResult:
    status: TypeLookup
    symbol: Optional[Symbol] = None
    owner: str = ""      # prefijo que SI resolvio ('dt' en 'dt.uint8')
    missing: str = ""    # componente que fallo ('uint8')
    available: Tuple[str, ...] = field(default=())  # tipos que el owner si publica


def resolve_nominal(name: str, scope: Scope) -> Optional[Symbol]:
    """Busca ``name`` en el namespace de TIPOS, caminando la cadena de scopes.

    Solo nombres SIMPLES; para los cualificados (``dt.int8``) usa
    :func:`lookup_type_path`, que además explica los fallos.
    """
    return scope.resolve_type(name)


def lookup_type_path(name: str, scope: Scope) -> TypeLookupResult:
    """Resuelve un nombre de tipo, simple (``Punto``) o CUALIFICADO (``dt.int8``).

    Un nombre cualificado atraviesa el namespace de VALORES en su raíz (un
    módulo importado es un valor) y luego desciende por ``Symbol.members``,
    que es un dict plano: cada salto es O(1), sin recorrer scopes.

    Camino rápido: sin puntos —el caso común— no se parte el string ni se
    construye ninguna lista; es una sola búsqueda en la cadena de scopes.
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
                # import OPACO: la libreria no cargo y ya se reporto una vez.
                # Callar aqui evita una cascada de errores derivados por cada
                # uso del modulo (mismo criterio que 'collect.define_import').
                return TypeLookupResult(TypeLookup.OPAQUE)
            return TypeLookupResult(
                TypeLookup.NO_MEMBER, owner=".".join(parts[:i]), missing=part,
            )
        nxt = members.get(part)
        if nxt is None:
            return TypeLookupResult(
                TypeLookup.NO_MEMBER, owner=".".join(parts[:i]), missing=part,
                available=_type_names(members),
            )
        current = nxt

    if current.kind not in _TYPE_KINDS:
        return TypeLookupResult(TypeLookup.NOT_A_TYPE, current,
                                owner=".".join(parts[:-1]), missing=parts[-1])
    return TypeLookupResult(TypeLookup.OK, current)


def resolve_canonical(name: str, scope: Scope) -> Optional[Symbol]:
    """El Symbol del tipo cuyo nombre CANONICO es ``name`` (uso interno).

    Los tipos viajan canonicos ('caja.Caja': el alias con que la libreria se
    EXPORTA), pero el consumidor la importo quiza con otro alias
    (``#import cont.caja as cj``). Buscar 'caja.Caja' como ruta tomaba 'caja'
    por un alias de import que ahi no existe, y la pregunta del compilador
    se respondia mal en silencio: un ``Caja<R>`` de libreria "no poseia nada"
    y el destructor de su ``R`` no corria nunca.

    NO sirve para resolver lo que ESCRIBE el usuario (eso es
    :func:`lookup_type_path`): alli un alias no importado tiene que seguir
    siendo un error. Esto es para las preguntas internas —¿posee?, ¿es un
    enum?— sobre tipos que ya estan resueltos.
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
    """Busca en los exports de una libreria (y de sus submodulos)."""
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
