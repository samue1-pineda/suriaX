"""Sustituir parámetros de tipo y ligar los de una instancia."""

from __future__ import annotations

from compiler.syntax.types_ast import Type, TypeKind
from typing import Optional
from ..symbol_table import Symbol
from .canonical import _rebuild_function


def substitute(t: Optional[Type], mapa: dict) -> Optional[Type]:
    """Reemplaza los PARAMETROS de tipo de ``t`` por sus argumentos.

    Es lo que convierte la declaracion de un generico en un tipo concreto: el
    campo ``T ptr mutable`` de un ``Vector<T>``, visto a traves de un
    ``Vector<int>``, es ``int ptr mutable``. Sin esto los genericos serian
    sintaxis sin significado — el consumidor escribiria ``Vector<int>`` y el
    compilador seguiria viendo ``T``.

    Recorre los envoltorios (``ptr``/``?``/``error``) y los argumentos de un
    generico anidado (``Vector<Vector<T>>``). ``Type`` es frozen, asi que
    reconstruye solo lo que cambia: si no hay nada que sustituir devuelve el
    MISMO objeto, que es el caso de casi todos los tipos de un programa.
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
        # 'fn(T ptr, T ptr) -> int' dentro de 'Vector<T>', visto desde un
        # 'Vector<int>', es 'fn(int ptr, int ptr) -> int'
        return _rebuild_function(t, lambda x: substitute(x, mapa))
    if t.inner is None:
        return t
    inner = substitute(t.inner, mapa)
    if inner is t.inner:
        return t
    return Type(t.kind, name=t.name, inner=inner, mut=t.mut)


def bindings(symbol: Symbol, t: Optional[Type]) -> dict:
    """Mapa ``parametro -> argumento`` de un uso concreto de un generico.

    Vacio si el tipo no es generico, que es lo que hace que :func:`substitute`
    salga por el camino rapido en la inmensa mayoria de los casos.
    """
    if not symbol.type_params or t is None or not t.args:
        return {}
    return dict(zip(symbol.type_params, t.args))


def mentions_param(t: Optional[Type], params) -> bool:
    """¿``t`` nombra alguno de los parámetros de tipo ``params`` (``T``,
    ``Caja<T>``, ``T ptr``)? Es la pregunta de un GENÉRICO: lo que se sabe de
    un ``T`` depende de con qué se instancie."""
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
