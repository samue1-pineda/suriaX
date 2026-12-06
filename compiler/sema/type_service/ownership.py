"""Qué tipos tienen destructor (poseen recursos)."""

from __future__ import annotations

from compiler.syntax.types_ast import Type, TypeKind
from typing import Optional
from ..hooks import HookKind
from ..symbol_table import Scope, SymbolKind, SymbolTable
from .canonical import canonical_name
from .lookup import resolve_canonical
from .substitution import bindings, substitute


def owns_resources(t: Optional[Type], scope: Scope, table: SymbolTable) -> bool:
    """¿Un valor de tipo ``t`` tiene una obligación de destrucción?

    1. Un ``ptr T`` no posee: es un préstamo.
    2. Un nominal posee si declara ``__free__``.
    3. Un ``struct`` posee si algún campo por valor posee.
    4. Un campo ``R ptr`` posee si ``R`` posee (solo en campos).
    5. Un ``enum`` posee si el payload de alguna variante posee.

    ``T?`` y ``error T`` poseen si lo envuelto posee; los primitivos y los
    nombres que no resuelven, no.
    """
    return _posee(t, scope, table, set())


def _posee(t: Optional[Type], scope: Scope, table: SymbolTable,
           visitados: set) -> bool:
    if t is None:
        return False
    kind = t.kind
    if kind is TypeKind.POINTER:
        return False                      # regla 1
    if kind is TypeKind.NULLABLE or kind is TypeKind.ERROR:
        return _posee(t.inner, scope, table, visitados)
    if kind is not TypeKind.NOMINAL or t.name is None:
        return False

    simbolo = resolve_canonical(t.name, scope)
    if simbolo is None:
        return False
    if table.lookup_hook(simbolo.name, HookKind.FREE) is not None \
            or table.lookup_hook(canonical_name(simbolo, t.name),
                                 HookKind.FREE) is not None:
        return True                       # regla 2
    if simbolo.kind is SymbolKind.ENUM and simbolo.members:
        if t in visitados:
            return False
        visitados.add(t)
        # regla 5 sobre el tipo concreto: el payload 'T' de 'Res<R, int>' es 'R'
        mapa = bindings(simbolo, t)
        return any(_posee(substitute(p, mapa), scope, table, visitados)
                   for item in simbolo.members.values()
                   for p in (item.param_types or ()))
    if simbolo.kind is not SymbolKind.STRUCT or not simbolo.members:
        return False

    # 'visitados' corta un struct de tamaño infinito, que rechaza otro sitio.
    # La clave es el tipo y no el nombre: 'Caja<Caja<R>>' tiene dos niveles.
    if t in visitados:
        return False
    visitados.add(t)
    # regla 3 sobre el tipo concreto: el campo 'T' de 'Caja<R>' es 'R'
    mapa = bindings(simbolo, t)
    return any(_field_owns(substitute(campo.type, mapa), scope, table, visitados)
               for campo in simbolo.members.values())


def _field_owns(t: Optional[Type], scope: Scope, table: SymbolTable,
                 visitados: set) -> bool:
    """Como :func:`_posee`, más la regla 4 (un ``R ptr`` en un campo)."""
    if t is not None and t.kind is TypeKind.POINTER:
        return _posee(t.inner, scope, table, visitados)
    return _posee(t, scope, table, visitados)


def field_owns_resources(t: Optional[Type], scope: Scope,
                         table: SymbolTable) -> bool:
    """¿Un campo de tipo ``t`` posee recursos? Añade la regla 4 de :func:`owns_resources`."""
    return _field_owns(t, scope, table, set())
