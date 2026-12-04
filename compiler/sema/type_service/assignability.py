"""Asignabilidad y el null de un literal."""

from __future__ import annotations

from compiler.syntax.types_ast import Type, TypeKind
from typing import Optional
from .equality import _same_nominal, _same_type_impl, es_desconocido


def is_assignable(target: Optional[Type], value: Optional[Type]) -> bool:
    """¿Un valor de tipo ``value`` puede asignarse a un binding ``target``?

    Conservador: si alguno de los dos tipos NO se conoce (ver
    :func:`es_desconocido`), se responde ``True`` — esta fase nunca rechaza un
    programa por información que no tiene (cero falsos positivos, ver
    ``ARQUITECTURA.md`` secc. 4.2).

    HOY: identidad estructural estricta + unificación nominal por nombre-hoja
    (``point.Point`` = ``Point``) + ``T`` asignable a ``T?``.
    FUTURO (Fase 3): coerciones numéricas, genéricos, unificación fina.
    """
    if es_desconocido(target) or es_desconocido(value):
        return True
    if target == value or _same_nominal(target, value):
        return True
    if target.kind is TypeKind.FUNCTION:
        # un valor funcion entra SOLO en su tipo exacto (ni varianza ni
        # conversiones): 'fn(int) -> int' no es un 'fn(int) -> int?'. Lo que
        # se compara es la identidad modulo calificacion de los nominales
        # ('fn(a.Node)' y 'fn(Node)' dentro de 'a' son el mismo tipo).
        return _same_type_impl(target, value)
    # T? = T y T? = U?  (envolver en nullable nunca pierde informacion). Se
    # RECURRE al inner para que las coerciones internas compongan: un
    # 'ptr mutable T' es asignable a 'ptr T?' (soltar mutabilidad DENTRO del
    # nullable). 'null' lo cubre 'unify_literal_null', no esta rama.
    if target.kind is TypeKind.NULLABLE:
        inner_value = value.inner if value.kind is TypeKind.NULLABLE else value
        return is_assignable(target.inner, inner_value)
    # modelo de errores por EXCEPCIONES: 'error T' es transparente en la ruta
    # de exito (el throw es control de flujo aparte). Un valor 'error T' se
    # usa como T (lo que devuelve la funcion cuando NO lanza), y un T plano
    # es un 'error T' valido (variante sin error). Se compara el nucleo.
    tv = value.inner if value.kind is TypeKind.ERROR else value
    tt = target.inner if target.kind is TypeKind.ERROR else target
    if (value.kind is TypeKind.ERROR or target.kind is TypeKind.ERROR) \
            and tv is not None and tt is not None and tv == tt:
        return True
    # 'ptr mutable T' es asignable a 'ptr T': SOLTAR el permiso de escritura
    # siempre es seguro (la direccion contraria nunca: ganaria permisos).
    if (
        target.kind is TypeKind.POINTER and value.kind is TypeKind.POINTER
        and value.mut and not target.mut
        and (target.inner == value.inner
             or _same_nominal(target.inner, value.inner))
    ):
        return True
    return False


def unify_literal_null(target: Optional[Type]) -> bool:
    """¿El literal ``null`` es asignable a ``target``?

    HOY: ``null`` unifica con cualquier ``NullableType`` (y con lo
    desconocido, por la misma regla conservadora de :func:`is_assignable`).
    """
    return target is None or target.kind is TypeKind.NULLABLE
