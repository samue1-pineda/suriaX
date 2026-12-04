"""El nombre canónico de un tipo (<unidad>.<Nombre>)."""

from __future__ import annotations

from compiler.syntax.types_ast import Type, TypeKind
from typing import Optional
from ..symbol_table import Scope, Symbol
from .lookup import TypeLookup, lookup_type_path


def canonical_name(symbol: Symbol, written: str = "") -> str:
    """Nombre CANONICO del tipo que declara ``symbol``.

    El usuario escribe ``dt.int8``; la libreria registro sus hooks y sus
    conversiones bajo el nombre con el que DECLARO el tipo (``int8``). Sin
    esta traduccion el par no se encuentra y el tipo queda inservible fuera
    de su libreria.

    ``Symbol.type_name`` es la fuente cuando el simbolo declara un tipo: lo
    fija ``collect`` ya calificado con su unidad, y sirve igual para un
    struct/enum que para un alias ``const type int8`` — cuyo ``Symbol.type``
    es el metatipo y no un nominal del que sacar el nombre.

    Para los que no lo traen (parametros de tipo, simbolos importados) se
    cae a ``Symbol.type`` si es nominal y luego a ``Symbol.name``.
    ``written`` es la ultima red si el simbolo no trae ninguno.
    """
    if symbol.type_name:
        return symbol.type_name
    t = symbol.type
    if t is not None and t.kind is TypeKind.NOMINAL:
        return t.name
    return symbol.name or written


def canonical(t: Optional[Type], scope: Scope) -> Optional[Type]:
    """Reescribe el NUCLEO nominal de ``t`` con su nombre canonico.

    ``dt.int8 ptr`` -> ``dt_variables.int8 ptr``, y tambien al reves: dentro
    de la libreria que lo declara, ``int8`` -> ``dt_variables.int8``. Los
    envoltorios (``ptr``/``?``/``error``) y los argumentos de un generico se
    conservan, canonicalizando tambien los argumentos — ``Vector<Node>`` y
    ``Vector<a.Node>`` tienen que dar el mismo tipo o el generico volveria a
    unificar lo que no debe.

    NO se puede atajar por "no lleva punto": la calificacion se AÑADE tanto
    como se quita desde que un tipo se llama ``a.Node`` tambien dentro de
    ``a`` (ver ``SemanticContext.qualify``).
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
        # 'fn(a.Node) -> int': los parametros y el retorno son tipos como
        # cualquier otro, y la identidad del tipo funcion es la suya
        return _rebuild_function(t, lambda x: canonical(x, scope))
    if t.inner is None:
        return t
    inner = canonical(t.inner, scope)
    if inner is t.inner:
        return t
    return Type(t.kind, name=t.name, inner=inner, mut=t.mut)


def _rebuild_function(t: Type, f) -> Type:
    """``t`` (un tipo funcion) con ``f`` aplicada a sus parametros y a su
    retorno. Devuelve el MISMO objeto si nada cambia: es el camino de casi
    todos los tipos, y ``Type`` es frozen."""
    params = tuple(f(p) for p in t.args)
    ret = f(t.inner)
    if ret is t.inner and all(x is y for x, y in zip(params, t.args)):
        return t
    return Type(TypeKind.FUNCTION, inner=ret, args=params)
