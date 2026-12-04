"""Detectar un tipo que se contiene a sí mismo por valor."""

from __future__ import annotations

from compiler.syntax.types_ast import Type, TypeKind, unwrap
from typing import Optional, Tuple
from ..symbol_table import Scope, SymbolKind
from .lookup import resolve_nominal
from .substitution import bindings, substitute


def infinite_size_path(name: str, scope: Scope) -> Optional[Tuple[str, ...]]:
    """El camino de campos que hace de ``name`` un tipo de tamaño INFINITO, o
    ``None`` si tiene tamaño finito.

    ``struct { S s; } S;`` no cabe en ninguna cantidad de memoria: cada ``S``
    contendría otro. Lo mismo entre varios (``A`` contiene ``B``, ``B``
    contiene ``A``).

    La distinción que decide es la MISMA que gobierna la propiedad
    (:func:`owns_resources`): un puntero **no contiene**, se refiere. Por eso
    ``struct { S ptr sig; } S;`` es legítimo y es como se escribe una lista.
    Y por eso este recorrido termina: solo baja por campos POR VALOR.

    Devuelve el camino (``("s",)``, ``("b", "a")``) para que el diagnóstico
    pueda señalar por dónde se cierra el ciclo, no solo que existe.
    """
    return _infinite_path(Type(TypeKind.NOMINAL, name=name), scope, name,
                            (), set())


def _infinite_path(actual: Optional[Type], scope: Scope, objetivo: str,
                     ruta: Tuple[str, ...],
                     vistos: set) -> Optional[Tuple[str, ...]]:
    """``ruta`` son los CAMPOS recorridos; ``vistos``, los TIPOS ya abiertos.

    Son dos cosas distintas y antes eran una sola: la guarda comparaba el
    nombre de un TIPO contra la lista de nombres de CAMPO, así que un ciclo
    ajeno al objetivo (``A`` -> ``B`` -> ``C`` -> ``B``) no se detenía y el
    recorrido se colgaba salvo que campo y tipo se llamaran igual.
    """
    if actual is None or actual.name is None:
        return None
    simbolo = resolve_nominal(actual.name, scope)
    if simbolo is None or simbolo.kind is not SymbolKind.STRUCT:
        return None
    if actual in vistos:
        return None           # otro ciclo, ajeno a 'objetivo': lo reporta el suyo
    vistos = vistos | {actual}
    # El campo de un generico se declara como 'T': sin sustituir, un ciclo que
    # pasa POR el generico ('struct { Caja<S> c; } S;') era invisible y el
    # tipo de tamano infinito se aceptaba.
    mapa = bindings(simbolo, actual)
    for campo in (simbolo.members or {}).values():
        t = unwrap(substitute(campo.type, mapa), TypeKind.NULLABLE, TypeKind.ERROR)
        if t is None or t.kind is not TypeKind.NOMINAL or t.name is None:
            continue          # primitivo, puntero: tamano conocido
        if t.name == objetivo:
            return ruta + (campo.name,)
        hallado = _infinite_path(t, scope, objetivo, ruta + (campo.name,),
                                   vistos)
        if hallado is not None:
            return hallado
    return None
