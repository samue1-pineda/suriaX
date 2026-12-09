"""Funciones puras sobre tipos."""

from __future__ import annotations

import dataclasses
from compiler.errors import ASTError
from compiler.syntax.types_ast import Type, TypeKind, pointer_of, unwrap
from typing import Optional
from .. import type_service
from ..extensions import format_type
from ..hooks import HookKind
from ..symbol_table import Symbol, SymbolKind
from .constants import _BITS, _BYTE_BITS, _VOID


def opaque_error_use(t: Optional[Type], what: str, node) -> Optional[ASTError.TypeMismatchError]:
    """AST006 si ``t`` es el ``error`` opaco de un ``catch (e)`` y ``what``
    (``print``, un campo, una interpolación) lo usa como otro tipo."""
    if not type_service.is_bare_error(t):
        return None
    return ASTError.TypeMismatchError(
        f"{what} no se aplica al 'error' de un 'catch (e)'{OPAQUE_ERROR_HINT}",
        line=node.ln, column=node.col,
    )


OPAQUE_ERROR_HINT = (
    ": es opaco y solo se relanza ('throw e') o pasa a otro 'error'; para "
    "usarlo, atrápalo con su tipo ('catch (str e)', 'catch (MiError e)')")


def _comparable(t: Type) -> Type:
    """El tipo que decide si dos valores se pueden comparar: sin el '?' ni
    el 'error' que lo envuelven y sin la mutabilidad de un puntero."""
    t = unwrap(t, TypeKind.NULLABLE, TypeKind.ERROR, keep_bare=True)
    if t.kind is TypeKind.POINTER and t.inner is not None:
        return Type(TypeKind.POINTER, inner=_comparable(t.inner))
    return t


def _arithmetic(t: Type, operador: str) -> bool:
    """¿``operador`` se aplica a valores de tipo ``t``?

    Un ``byte`` solo se enmascara (``&``, ``|``, ``^``); para calcular, ``cast<int>``.
    """
    if t.kind is TypeKind.BYTE:
        return operador in _BYTE_BITS
    if operador in _BITS:
        return t.kind is TypeKind.INT
    if t.kind in (TypeKind.INT, TypeKind.FLOAT):
        return True
    return operador == "+" and t.kind is TypeKind.STR


def _read_only_view(t: Optional[Type]) -> Optional[Type]:
    """El tipo con que una lambda ve lo capturado: ``ptr mutable`` (también
    bajo ``?``) pasa a ``ptr``."""
    if t is None:
        return None
    if t.kind is TypeKind.POINTER and t.mut:
        return pointer_of(t.inner, mut=False)
    if t.kind is TypeKind.NULLABLE and t.inner is not None \
            and t.inner.kind is TypeKind.POINTER and t.inner.mut:
        return dataclasses.replace(t, inner=pointer_of(t.inner.inner, mut=False))
    return t


def _print_of_primitive(t: Type) -> Symbol:
    """El ``HookRef`` de ``print(x)`` con ``x`` primitivo: el dueño es el
    primitivo y cada motor lo escribe como ``{x}`` en un f-string."""
    return Symbol(name="__print__", kind=SymbolKind.HOOK, ln=0, col=0,
                  type=_VOID, hook_kind=HookKind.PRINT,
                  hook_owner=format_type(t))


def _bound_print(param: str) -> Symbol:
    """El ``HookRef`` de ``print(x)`` con ``x: T`` y ``T: Print``: el dueño
    es el parámetro y se despacha por la instancia."""
    return Symbol(name="__print__", kind=SymbolKind.HOOK, ln=0, col=0,
                  type=_VOID, hook_kind=HookKind.PRINT, hook_owner=param)


def _mentions_self(t: Optional[Type]) -> bool:
    """¿El tipo es o envuelve el placeholder ``self`` de un trait?"""
    while t is not None:
        if t.kind is TypeKind.SELF:
            return True
        t = t.inner
    return False


def _leaf_equal(a: Optional[str], b: Optional[str]) -> bool:
    """¿Dos nombres nominales nombran el mismo tipo, salvo calificación?"""
    if a is None or b is None:
        return False
    return a.rsplit(".", 1)[-1] == b.rsplit(".", 1)[-1]


def _kind_text(symbol: Symbol) -> str:
    """Cómo se llama, para un mensaje, la clase de un símbolo."""
    return {
        SymbolKind.IMPORT: "un modulo",
        SymbolKind.ENUM_ITEM: "un item de enum sin datos (un valor, no un "
                              "constructor)",
        SymbolKind.TYPE: "un tipo",
        SymbolKind.STRUCT: "un tipo",
        SymbolKind.ENUM: "un tipo",
    }.get(symbol.kind, f"un {symbol.kind.name.lower()}")


def _is_pointer(t: Optional[Type]) -> bool:
    """``ptr T`` o ``ptr T?``: un préstamo, cuyo contenido no es propio."""
    return _pointer_core(t) is not None


def _pointer_core(t: Optional[Type]) -> Optional[Type]:
    """El ``POINTER`` de ``t`` (``C ptr`` o ``C ptr?``), o ``None``."""
    t = unwrap(t, TypeKind.NULLABLE)
    return t if t is not None and t.kind is TypeKind.POINTER else None


def _optional_content(t: Optional[Type]) -> Optional[Type]:
    """El ``T`` de un sujeto ``T?`` o ``error T?``, o ``None``. Un ``T? ptr``
    no cuenta: el ``match`` lo desreferencia."""
    t = unwrap(t, TypeKind.ERROR, keep_bare=True)
    if t is None or t.kind is not TypeKind.NULLABLE:
        return None
    return t.inner


def _is_bare_param(t: Optional[Type], genericos) -> bool:
    """¿``t`` es uno de los parámetros de tipo ``genericos`` (``T``, no
    ``Caja<T>`` ni ``T ptr``)?"""
    return t is not None and t.kind is TypeKind.NOMINAL and not t.args \
        and t.name in genericos


def _is_type_param(declarado: Optional[Type], type_params) -> bool:
    """¿El tipo declarado de un parámetro es un parámetro de tipo (``T``)?"""
    return (declarado is not None and declarado.kind is TypeKind.NOMINAL
            and declarado.name in (type_params or ()))


def _map_by_receiver(metodo: Symbol, receptor: Optional[Type]) -> dict:
    """``parámetro -> argumento`` emparejando el receptor declarado del
    método (``Vector<T> ptr self``) con el receptor real.

    Sirve donde el tipo del receptor no resuelve por su nombre (desde el
    consumidor de una librería).
    """
    if receptor is None or not receptor.args or not metodo.param_types:
        return {}
    declarado = _core(metodo.param_types[0])
    if declarado is None or len(declarado.args) != len(receptor.args):
        return {}
    return {p.name: real for p, real in zip(declarado.args, receptor.args)
            if p.kind is TypeKind.NOMINAL and p.name}


def _core(t: Optional[Type]) -> Optional[Type]:
    """El nominal núcleo de ``t``, sin ``ptr``/``?``."""
    return unwrap(t, TypeKind.POINTER, TypeKind.NULLABLE)


