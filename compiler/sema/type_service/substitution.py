"""Sustituir parámetros de tipo y ligar los de una instancia."""

from __future__ import annotations

from compiler.syntax.types_ast import Type, TypeKind
from typing import Optional
from ..symbol_table import Symbol
from .canonical import _rebuild_function


def substitute(t: Optional[Type], mapa: dict) -> Optional[Type]:
    """Reemplaza los parámetros de tipo de ``t`` según ``mapa``.

    Recorre envoltorios, tipos función y argumentos anidados; devuelve el
    mismo objeto si nada cambia.
    """
    if t is None or not mapa:
        return t
    if t.kind is TypeKind.NOMINAL:
        if not t.args:
            reemplazo = mapa.get(t.name)
            return reemplazo if reemplazo is not None else t
        args = tuple(substitute(a, mapa) for a in t.args)
        return t if args == t.args else Type(TypeKind.NOMINAL, name=t.name,
                                             args=args)
    if t.kind is TypeKind.FUNCTION:
        return _rebuild_function(t, lambda x: substitute(x, mapa))
    if t.inner is None:
        return t
    inner = substitute(t.inner, mapa)
    if inner is t.inner:
        return t
    return Type(t.kind, name=t.name, inner=inner, mut=t.mut)


def bindings(symbol: Symbol, t: Optional[Type]) -> dict:
    """Mapa ``parámetro -> argumento`` de un uso concreto de un genérico
    (vacío si no es genérico)."""
    if not symbol.type_params or t is None or not t.args:
        return {}
    return dict(zip(symbol.type_params, t.args))


def mentions_param(t: Optional[Type], params) -> bool:
    """¿``t`` nombra alguno de los parámetros de tipo ``params`` (``T``,
    ``Caja<T>``, ``T ptr``)?"""
    if t is None or not params:
        return False
    if t.kind is TypeKind.NOMINAL:
        if not t.args and t.name in params:
            return True
        return any(mentions_param(a, params) for a in t.args)
    if t.kind is TypeKind.FUNCTION:
        return any(mentions_param(a, params) for a in t.args) \
            or mentions_param(t.inner, params)
    return mentions_param(getattr(t, "inner", None), params)
