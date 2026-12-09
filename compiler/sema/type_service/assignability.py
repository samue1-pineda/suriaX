"""Asignabilidad y el null de un literal."""

from __future__ import annotations

from compiler.syntax.types_ast import Type, TypeKind
from typing import Optional
from .equality import _same_nominal, _same_type_impl, es_desconocido


def is_assignable(target: Optional[Type], value: Optional[Type]) -> bool:
    """¿Un valor de tipo ``value`` puede asignarse a un binding ``target``?

    Si alguno de los dos es desconocido (:func:`es_desconocido`) responde
    ``True``, salvo una excepción: el ``error`` sin envolver de un
    ``catch (e)`` es **opaco** y solo va a otro ``error`` (para usar el valor
    hay que atraparlo con su tipo). Al revés no hay límite: cualquier valor
    se puede lanzar, así que cualquiera cabe en un ``error``. Aparte de la
    identidad, solo admite ``T`` -> ``T?``, ``error T`` <-> ``T`` y
    ``ptr mutable T`` -> ``ptr T``.
    """
    if is_bare_error(target):
        return True
    if is_bare_error(value):
        return target is None
    if es_desconocido(target) or es_desconocido(value):
        return True
    if target == value or _same_nominal(target, value):
        return True
    if target.kind is TypeKind.FUNCTION:
        # solo su tipo exacto: 'fn(int) -> int' no es un 'fn(int) -> int?'
        return _same_type_impl(target, value)
    # se recurre al inner para que compongan: 'ptr mutable T' -> 'ptr T?'
    if target.kind is TypeKind.NULLABLE:
        inner_value = value.inner if value.kind is TypeKind.NULLABLE else value
        return is_assignable(target.inner, inner_value)
    # 'error T' es transparente en la ruta de éxito: el throw va aparte
    tv = value.inner if value.kind is TypeKind.ERROR else value
    tt = target.inner if target.kind is TypeKind.ERROR else target
    if (value.kind is TypeKind.ERROR or target.kind is TypeKind.ERROR) \
            and tv is not None and tt is not None and tv == tt:
        return True
    # soltar el permiso de escritura es seguro; ganarlo, nunca
    if (
        target.kind is TypeKind.POINTER and value.kind is TypeKind.POINTER
        and value.mut and not target.mut
        and (target.inner == value.inner
             or _same_nominal(target.inner, value.inner))
    ):
        return True
    return False


def is_bare_error(t: Optional[Type]) -> bool:
    """¿``t`` es el ``error`` sin envolver (el de un ``catch (e)``)?"""
    return t is not None and t.kind is TypeKind.ERROR and t.inner is None


def unify_literal_null(target: Optional[Type]) -> bool:
    """¿El literal ``null`` es asignable a ``target`` (nullable o desconocido)?"""
    return target is None or target.kind is TypeKind.NULLABLE
