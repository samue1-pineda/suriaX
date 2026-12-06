"""Cuándo dos tipos son el mismo, y el tipo desconocido."""

from __future__ import annotations

from compiler.syntax.types_ast import Type, TypeKind
from typing import Optional, Tuple
from .lookup import _TYPE_KINDS


def _type_names(members) -> Tuple[str, ...]:
    """Los miembros que nombran un tipo, para el '(disponibles: ...)' del error."""
    return tuple(sorted(
        n for n, s in members.items() if s.kind in _TYPE_KINDS
    ))


def _leaf(name: Optional[str]) -> Optional[str]:
    """El último componente de un nombre nominal (``point.Point`` -> ``Point``)."""
    return name.rsplit(".", 1)[-1] if name else name


def _same_nominal(a: Optional[Type], b: Optional[Type]) -> bool:
    """¿``a`` y ``b`` son el mismo tipo nominal?

    Por nombre completo (los dos llegan canónicos) y con los argumentos de
    tipo invariantes: ``Vector<int>`` no es ``Vector<str>``.
    """
    return (a is not None and b is not None
            and a.kind is TypeKind.NOMINAL and b.kind is TypeKind.NOMINAL
            and a.name == b.name
            and len(a.args) == len(b.args)
            and all(_same_type_impl(x, y) for x, y in zip(a.args, b.args)))


def same_type(a: Optional[Type], b: Optional[Type]) -> bool:
    """¿``a`` y ``b`` son exactamente el mismo tipo (módulo calificación)?

    Para las posiciones sin conversiones, ni soltar mutabilidad (el defecto
    de ``x ?? d``)."""
    return _same_type_impl(a, b)


def _same_type_impl(a: Optional[Type], b: Optional[Type]) -> bool:
    """Igualdad de tipos módulo calificación de los nominales.

    Los argumentos de tipo se comparan así y no con :func:`is_assignable`:
    ``Vector<ptr mutable int>`` no es ``Vector<ptr int>``.
    """
    if a is None or b is None:
        return a is b
    if a == b:
        return True
    if a.kind is not b.kind:
        return False
    if a.kind is TypeKind.NOMINAL:
        return _same_nominal(a, b)
    if a.kind is TypeKind.FUNCTION:
        # invariante en parámetros y retorno
        return len(a.args) == len(b.args) \
            and all(_same_type_impl(x, y) for x, y in zip(a.args, b.args)) \
            and _same_type_impl(a.inner, b.inner)
    return a.mut == b.mut and _same_type_impl(a.inner, b.inner)


def es_desconocido(t: Optional[Type]) -> bool:
    """¿``t`` no dice nada del valor? ``None`` (no inferido) o ``error`` sin
    envolver (el de un ``catch (e)``: ``throw`` acepta cualquier valor)."""
    return t is None or (t.kind is TypeKind.ERROR and t.inner is None)


# 'lookup' lo usa en ejecución y no puede importarlo sin un ciclo
from . import lookup as _lookup_module  # noqa: E402
_lookup_module._type_names = _type_names
