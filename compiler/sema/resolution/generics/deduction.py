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
        """Liga los parámetros de tipo de ``symbol`` en esta llamada:
        ``(mapa, orígenes, fallo)``. Los escritos ganan; si no hay, se deducen."""
        if not symbol.type_params:
            return {}, {}, False
        escritos = self.types.bind_call(node, symbol)
        if escritos:
            return dict(zip(symbol.type_params, escritos)), {}, False
        return self._deduce(symbol.type_params, symbol.param_types or (),
                            node, arg_types, _call_name(node, symbol))

    def _deduce(self, params, declared, node: ast.Call, arg_types: list,
                name: str):
        """Deduce ``params`` de los argumentos: un subconjunto de
        [temp.deduct.call] de C++ (ISO/IEC 14882), sin conversiones.

        Devuelve ``(mapa, orígenes, fallo)``; ``fallo`` si dos argumentos dan
        tipos distintos al mismo parámetro (``AST007``).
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
        """Recorre ``formal`` y ``actual`` a la vez ligando parámetros de tipo.

        Devuelve ``None`` o el conflicto ``(parámetro, tipo anterior,
        argumento anterior, tipo nuevo)``. Una forma que no casa no deduce nada.
        """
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
        """¿Dos nominales nombran el mismo tipo, por su nombre canónico?"""
        if a.name == b.name:
            return True
        ca, cb = self._canonical(a), self._canonical(b)
        return ca is not None and cb is not None and ca.name == cb.name

    def _undeduced_reason(self, param: str, declared, ret: Optional[Type],
                          node: ast.Call, arg_types: list) -> str:
        """Por qué ``param`` no se dedujo de esta llamada, para ``AST007``."""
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
