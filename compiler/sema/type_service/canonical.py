"""El nombre canónico de un tipo (<unidad>.<Nombre>)."""

from __future__ import annotations

from compiler.syntax.types_ast import Type, TypeKind
from typing import Optional
from ..symbol_table import Scope, Symbol
from .lookup import TypeLookup, lookup_type_path


def canonical_name(symbol: Symbol, written: str = "") -> str:
    """Nombre canónico del tipo que declara ``symbol``.

    En orden: ``Symbol.type_name``, ``Symbol.type`` si es nominal,
    ``Symbol.name`` y por último ``written``.
    """
    if symbol.type_name:
        return symbol.type_name
    t = symbol.type
    if t is not None and t.kind is TypeKind.NOMINAL:
        return t.name
    return symbol.name or written


def canonical(t: Optional[Type], scope: Scope) -> Optional[Type]:
    """Reescribe el núcleo nominal de ``t`` y sus argumentos con el nombre canónico.

    ``dt.int8 ptr`` -> ``dt_variables.int8 ptr``; dentro de la librería,
    ``int8`` -> ``dt_variables.int8``. No se puede atajar por "no lleva
    punto": la calificación también se añade.
    """
    if t is None:
        return None
    if t.kind is TypeKind.NOMINAL:
        result = lookup_type_path(t.name, scope)
        if result.status is not TypeLookup.OK or result.symbol is None:
            return t
        name = canonical_name(result.symbol, t.name)
        args = tuple(canonical(a, scope) for a in t.args)
        if name == t.name and all(x is y for x, y in zip(args, t.args)):
            return t
        return Type(TypeKind.NOMINAL, name=name, args=args)
    if t.kind is TypeKind.FUNCTION:
        return _rebuild_function(t, lambda x: canonical(x, scope))
    if t.inner is None:
        return t
    inner = canonical(t.inner, scope)
    if inner is t.inner:
        return t
    return Type(t.kind, name=t.name, inner=inner, mut=t.mut)


def _rebuild_function(t: Type, f) -> Type:
    """``t`` (tipo función) con ``f`` aplicada a parámetros y retorno; el
    mismo objeto si nada cambia."""
    params = tuple(f(p) for p in t.args)
    ret = f(t.inner)
    if ret is t.inner and all(x is y for x, y in zip(params, t.args)):
        return t
    return Type(TypeKind.FUNCTION, inner=ret, args=params)
