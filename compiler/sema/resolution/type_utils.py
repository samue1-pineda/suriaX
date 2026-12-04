"""Funciones puras sobre tipos."""

from __future__ import annotations

import dataclasses
from compiler.syntax.types_ast import Type, TypeKind, pointer_of, unwrap
from typing import Optional
from ..extensions import format_type
from ..hooks import HookKind
from ..symbol_table import Symbol, SymbolKind
from .constants import _BITS, _BYTE_BITS, _VOID


def _comparable(t: Type) -> Type:
    """El tipo que decide si dos valores se pueden comparar: sin el '?' ni
    el 'error' que lo envuelven y sin la mutabilidad de un puntero."""
    t = unwrap(t, TypeKind.NULLABLE, TypeKind.ERROR, keep_bare=True)
    if t.kind is TypeKind.POINTER and t.inner is not None:
        return Type(TypeKind.POINTER, inner=_comparable(t.inner))
    return t


def _arithmetic(t: Type, operador: str) -> bool:
    """¿'operador' se aplica a valores de tipo 't'?

    Un ``byte`` es un DATO (un octeto de un archivo, de un protocolo), no un
    numero con el que se calcula: se compara y se enmascara (``&``, ``|``,
    ``^``, ``~``), que nunca sale de 0..255. Sumar o desplazar se hace en
    ``int`` (``cast<int>(b)``): asi un desborde no puede pasar sin verse."""
    if t.kind is TypeKind.BYTE:
        return operador in _BYTE_BITS
    if operador in _BITS:
        return t.kind is TypeKind.INT
    if t.kind in (TypeKind.INT, TypeKind.FLOAT):
        return True
    return operador == "+" and t.kind is TypeKind.STR


def _read_only_view(t: Optional[Type]) -> Optional[Type]:
    """El tipo con el que una lambda VE lo que captura: un ``ptr mutable``
    (tambien dentro de un ``?``) pasa a ``ptr``. Lo capturado se lee; la
    mutabilidad de un puntero puede perderse, nunca ganarse."""
    if t is None:
        return None
    if t.kind is TypeKind.POINTER and t.mut:
        return pointer_of(t.inner, mut=False)
    if t.kind is TypeKind.NULLABLE and t.inner is not None \
            and t.inner.kind is TypeKind.POINTER and t.inner.mut:
        return dataclasses.replace(t, inner=pointer_of(t.inner.inner, mut=False))
    return t


def _print_of_primitive(t: Type) -> Symbol:
    """El ``HookRef`` de ``print(x)`` con ``x`` un PRIMITIVO: el dueño es el
    primitivo (``int``) y no hay cuerpo que llamar. Cada motor lo escribe
    como un f-string escribe ``{x}``, sin salto de linea."""
    return Symbol(name="__print__", kind=SymbolKind.HOOK, ln=0, col=0,
                  type=_VOID, hook_kind=HookKind.PRINT,
                  hook_owner=format_type(t))


def _bound_print(param: str) -> Symbol:
    """El ``HookRef`` de ``print(x)`` con ``x: T`` y ``T: Print``: el dueño es
    el PARAMETRO, y cada motor lo despacha con el tipo de la instancia."""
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
    """¿Dos nombres nominales nombran el mismo tipo, salvo calificacion?"""
    if a is None or b is None:
        return False
    return a.rsplit(".", 1)[-1] == b.rsplit(".", 1)[-1]


def _kind_text(symbol: Symbol) -> str:
    """Como se llama, para un mensaje, la clase de un simbolo."""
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
    """El ``T`` de un sujeto ``T?`` (``error T?`` incluido: el error es
    transparente en la ruta de exito), o ``None`` si el sujeto no es un
    opcional. Un PUNTERO a un ``T?`` (``T? ptr``) no cuenta: el ``match``
    lo desreferencia y compara como siempre."""
    t = unwrap(t, TypeKind.ERROR, keep_bare=True)
    if t is None or t.kind is not TypeKind.NULLABLE:
        return None
    return t.inner


def _is_bare_param(t: Optional[Type], genericos) -> bool:
    """¿``t`` ES uno de los parametros de tipo ``genericos`` (``T``, no
    ``Caja<T>`` ni ``T ptr``)?"""
    return t is not None and t.kind is TypeKind.NOMINAL and not t.args \
        and t.name in genericos


def _is_type_param(declarado: Optional[Type], type_params) -> bool:
    """¿El tipo DECLARADO de un parametro es un parametro de tipo (``T``)?"""
    return (declarado is not None and declarado.kind is TypeKind.NOMINAL
            and declarado.name in (type_params or ()))


def _map_by_receiver(metodo: Symbol, receptor: Optional[Type]) -> dict:
    """``parametro -> argumento`` leyendo el RECEPTOR declarado del metodo.

    ``_substitution`` saca el mapa del SIMBOLO del tipo, y eso funciona
    mientras el tipo se pueda resolver por su nombre. Desde el consumidor de
    una libreria no se puede: el tipo llega canonicalizado (``Vector``) y en
    ese scope lo unico que resuelve es el cualificado (``vec.Vector``), asi
    que un metodo de un generico de libreria devolvia su ``T`` sin ligar.

    El metodo, en cambio, SI dice de que parametros habla: su primer
    parametro es ``Vector<T> ptr mutable self``, y esa ``T`` es el nombre a
    ligar. Se emparejan por posicion con los argumentos del receptor real.
    """
    if receptor is None or not receptor.args or not metodo.param_types:
        return {}
    declarado = _core(metodo.param_types[0])
    if declarado is None or len(declarado.args) != len(receptor.args):
        return {}
    return {p.name: real for p, real in zip(declarado.args, receptor.args)
            if p.kind is TypeKind.NOMINAL and p.name}


def _core(t: Optional[Type]) -> Optional[Type]:
    """El nominal 'nucleo' de ``t``, desenvolviendo ``ptr``/``?``. Es donde
    viven los argumentos de tipo de un generico."""
    return unwrap(t, TypeKind.POINTER, TypeKind.NULLABLE)


