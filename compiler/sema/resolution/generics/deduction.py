"""Deducción de los argumentos de tipo de una llamada."""

from __future__ import annotations

from compiler.errors import ASTError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind
from typing import Optional
from ... import type_service
from ...extensions import format_type
from ...symbol_table import Symbol
from ..node_utils import _call_name, _is_null_literal


class DeductionMixin:
    __slots__ = ()

    def _bind_generic(self, symbol: Symbol, node: ast.Call,
                        arg_types: list):
        """Los parametros de tipo de ``symbol`` -> los tipos de ESTA llamada.

        Devuelve ``(mapa, origenes, fallo)``. Dos vias, y la escrita gana:
        si la llamada trae argumentos de tipo (``make<int>(4)``) se usan
        esos —todos: ``SEM027`` si no son tantos como parametros—; si no,
        se DEDUCEN de los argumentos (:meth:`_deduce`). ``origenes`` dice de
        que argumento salio cada uno, para el error de una cota. Un generico
        que no se puede deducir no se adivina: lo que falte lo dice
        ``AST007`` (:meth:`_check_partial_call`).
        """
        if not symbol.type_params:
            return {}, {}, False
        escritos = self.types.bind_call(node, symbol)
        if escritos:
            return dict(zip(symbol.type_params, escritos)), {}, False
        return self._deduce(symbol.type_params, symbol.param_types or (),
                            node, arg_types, _call_name(node, symbol))

    def _deduce(self, params, declared, node: ast.Call, arg_types: list,
                name: str):
        """DEDUCCION de argumentos de tipo: un subconjunto de la de los
        templates de C++ ([temp.deduct.call], ISO/IEC 14882).

        De cada argumento con tipo ``A`` contra su parametro ``P``, solo en
        las formas ``T``, ``T ptr``, ``T?``, ``Nombre<..T..>`` (tambien
        anidado) y ``fn(..T..) -> R``. Las reglas, y lo que se dejo fuera:

        - Sin conversiones: ``A`` tiene que tener la MISMA forma que ``P`` y
          lo que liga ``T`` sale tal cual. Un ``int`` no liga el ``T`` de un
          ``T?`` (seria convertirlo); un ``int ptr mutable`` si liga el de un
          ``T ptr`` con ``T=int``, porque la mutabilidad es del puntero y no
          de ``T`` —que pueda pasarse ahi lo decide despues la comprobacion
          de siempre—.
        - Dos argumentos que dan tipos distintos para el mismo ``T`` son un
          error (``AST007``): no se elige uno.
        - Contexto no deducido: un ``null`` no da tipo, y un parametro que
          solo aparece en el retorno no sale de ningun argumento.
        - No hay deduccion parcial: o se escriben todos o ninguno.

        Devuelve ``(mapa, origenes, fallo)``; ``fallo`` si hubo conflicto.
        """
        params = frozenset(params)
        mapa: dict = {}
        found_at: dict = {}
        for index, (formal, arg, real) in enumerate(
                zip(declared, node.args, arg_types), start=1):
            if formal is None or real is None or _is_null_literal(arg) \
                    or not type_service.mentions_param(formal, params):
                continue
            conflict = self._deduce_from(formal, real, params, mapa,
                                         found_at, index)
            if conflict is None:
                continue
            param, before, where, now = conflict
            self.ctx.error(ASTError.CannotInferTypeError(
                f"no se puede deducir '{param}' en '{name}': el argumento "
                f"{where} lo da como '{format_type(before)}' y el argumento "
                f"{index} como '{format_type(now)}'. Al deducir no hay "
                "conversiones: tienen que ser el MISMO tipo. Convierte uno, o "
                f"escribe los argumentos de tipo ('{name}<...>(...)')",
                line=node.ln, column=node.col,
            ))
            return mapa, {}, True
        origins = {p: f"el argumento {i}" for p, i in found_at.items()}
        return mapa, origins, False

    def _deduce_from(self, formal: Optional[Type], actual: Optional[Type],
                     params: frozenset, mapa: dict, found_at: dict,
                     index: int):
        """Recorre ``formal`` (``P``) y ``actual`` (``A``) a la vez y liga
        cada parametro de tipo que encuentra. Devuelve ``None``, o el
        conflicto ``(parametro, tipo anterior, argumento anterior, tipo
        nuevo)``. Una forma que no casa no deduce nada de ESTE argumento: si
        el parametro sale de otro, la comprobacion de siempre dira que este
        no encaja; si no sale de ninguno, ``AST007`` dira por que."""
        if formal is None or actual is None \
                or type_service.es_desconocido(actual):
            return None
        kind = formal.kind
        if kind is TypeKind.NOMINAL and not formal.args \
                and formal.name in params:
            before = mapa.get(formal.name)
            if before is None:
                mapa[formal.name] = actual
                found_at[formal.name] = index
                return None
            if before != actual:
                return formal.name, before, found_at[formal.name], actual
            return None
        if actual.kind is not kind:
            return None
        if kind in (TypeKind.POINTER, TypeKind.NULLABLE):
            return self._deduce_from(formal.inner, actual.inner, params, mapa,
                                     found_at, index)
        if kind is TypeKind.NOMINAL:
            if len(formal.args) != len(actual.args) \
                    or not self._same_nominal(formal, actual):
                return None
            pairs = list(zip(formal.args, actual.args))
        elif kind is TypeKind.FUNCTION:
            if len(formal.args) != len(actual.args):
                return None
            pairs = list(zip(formal.args, actual.args))
            pairs.append((formal.inner, actual.inner))
        else:
            return None
        for sub_formal, sub_actual in pairs:
            conflict = self._deduce_from(sub_formal, sub_actual, params, mapa,
                                         found_at, index)
            if conflict is not None:
                return conflict
        return None

    def _same_nominal(self, a: Type, b: Type) -> bool:
        """¿Dos nominales nombran el MISMO tipo? Por su nombre canonico: la
        firma de una libreria dice ``vector.Vector`` y el llamador puede
        haberlo escrito ``vec.Vector``."""
        if a.name == b.name:
            return True
        ca, cb = self._canonical(a), self._canonical(b)
        return ca is not None and cb is not None and ca.name == cb.name

    def _undeduced_reason(self, param: str, declared, ret: Optional[Type],
                          node: ast.Call, arg_types: list) -> str:
        """Por que ``param`` no se dedujo de esta llamada, para ``AST007``."""
        one = frozenset({param})
        uses = [(i, t) for i, t in enumerate(declared, start=1)
                if type_service.mentions_param(t, one)]
        if not uses:
            return (f"'{param}' solo aparece en el retorno "
                    f"('{format_type(ret)}'), y de ahi no se deduce")
        parts = []
        for index, formal in uses:
            if index > len(node.args):
                continue
            arg, real = node.args[index - 1], arg_types[index - 1]
            if _is_null_literal(arg):
                parts.append(f"del argumento {index} solo llega 'null'")
            elif real is None:
                parts.append(f"el argumento {index} no tiene un tipo conocido")
            else:
                parts.append(f"el argumento {index} es '{format_type(real)}' "
                             f"y su parametro '{format_type(formal)}' no tiene "
                             "esa forma")
        return f"'{param}': " + ("; ".join(parts) or "no sale de ningun argumento")
