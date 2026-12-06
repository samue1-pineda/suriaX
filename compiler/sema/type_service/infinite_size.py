"""Detectar un tipo que se contiene a sí mismo por valor."""

from __future__ import annotations

from compiler.syntax.types_ast import Type, TypeKind, unwrap
from typing import Optional, Tuple
from ..symbol_table import Scope, SymbolKind
from .lookup import resolve_nominal
from .substitution import bindings, substitute


def infinite_size_path(name: str, scope: Scope) -> Optional[Tuple[str, ...]]:
    """Los campos (``("b", "a")``) por los que ``name`` se contiene a sí
    mismo por valor, o ``None`` si su tamaño es finito.

    Solo baja por campos por valor: un puntero no contiene.
    """
    return _infinite_path(Type(TypeKind.NOMINAL, name=name), scope, name,
                            (), set())


def _infinite_path(actual: Optional[Type], scope: Scope, objetivo: str,
                     ruta: Tuple[str, ...],
                     vistos: set) -> Optional[Tuple[str, ...]]:
    """``ruta`` son los campos recorridos; ``vistos``, los tipos ya abiertos
    (corta ciclos ajenos al objetivo, como ``A -> B -> C -> B``)."""
    if actual is None or actual.name is None:
        return None
    simbolo = resolve_nominal(actual.name, scope)
    if simbolo is None or simbolo.kind is not SymbolKind.STRUCT:
        return None
    if actual in vistos:
        return None           # otro ciclo, ajeno a 'objetivo': lo reporta el suyo
    vistos = vistos | {actual}
    # sustituir: el ciclo puede pasar por un genérico ('struct { Caja<S> c; } S;')
    mapa = bindings(simbolo, actual)
    for campo in (simbolo.members or {}).values():
        t = unwrap(substitute(campo.type, mapa), TypeKind.NULLABLE, TypeKind.ERROR)
        if t is None or t.kind is not TypeKind.NOMINAL or t.name is None:
            continue          # primitivo, puntero: tamaño conocido
        if t.name == objetivo:
            return ruta + (campo.name,)
        hallado = _infinite_path(t, scope, objetivo, ruta + (campo.name,),
                                   vistos)
        if hallado is not None:
            return hallado
    return None
