"""Aridad y argumentos de una llamada, también de métodos y genéricos parciales."""

from __future__ import annotations

from compiler.errors import ASTError, SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind
from typing import Optional
from ... import type_service
from ...extensions import format_type
from ...symbol_table import Symbol, SymbolKind
from ..constants import _DEDUCTION_RULE
from ..node_utils import _call_name, _is_null_literal
from ..type_utils import _core


class CallArgumentsMixin:
    __slots__ = ()

    # ------------------------------------------------------------------ #
    # helpers
    # ------------------------------------------------------------------ #
    def _check_call(self, symbol: Symbol, node: ast.Call,
                    arg_types: list[Optional[Type]]) -> Optional[Type]:
        """Valida una llamada resuelta a un símbolo: ARIDAD (``SEM008``) y, si
        concuerda, el TIPO de cada argumento contra su parámetro (``AST006``,
        misma familia que init/asignación).

        Conservador: un tipo de argumento desconocido (``None``) pasa, igual
        que en init/asignación — cero falsos positivos (ver ``ARQUITECTURA.md``
        secc. 4.2). Sin coerciones implícitas: ``print(int)`` es un error de
        tipos; para imprimir un entero usa una f-string (``print(f"{x}")``) o
        ``cast<str>(x)``. La compatibilidad (incluida la mutabilidad de
        punteros: ``ptr mutable T`` -> ``ptr T`` sí, la inversa no) la decide
        ``type_service.is_assignable`` — nunca se compara ``Type`` a mano."""
        expected = symbol.param_types
        if expected is None:
            return symbol.type
        self._mark_function_args(
            node, expected,
            "host" if symbol.prototype else
            "variant" if symbol.kind is SymbolKind.ENUM_ITEM else "")
        # GENERICO: 'make<int>(4)' o 'primero(1)'. La firma esta escrita con
        # los parametros de tipo sin ligar ('T'), asi que antes de comparar
        # nada hay que sustituirlos. Es la misma operacion que hace un literal
        # de struct generico, con el mismo servicio.
        mapa, origins, failed = self._bind_generic(symbol, node, arg_types)
        if failed:
            # la deduccion fallo (dos argumentos dan tipos distintos, AST007
            # ya dicho): sin mapa no hay firma con la que comparar nada mas
            # que la aridad
            if len(node.args) != len(expected):
                self.ctx.error(SemanticError.CallArityError(
                    f"'{symbol.name}' espera {len(expected)} argumento(s), "
                    f"recibe {len(node.args)}",
                    line=node.ln, column=node.col,
                ))
            return None
        unbound = self._missing_type_arguments(symbol, node, mapa)
        if unbound:
            return self._check_partial_call(symbol, node, mapa, unbound,
                                            arg_types)
        # el RETORNO se sustituye igual que los parametros: 'make<int>(4)'
        # produce un 'Vector<int>', no un 'Vector<T>'. Sin esto la llamada
        # entregaria un tipo con una 'T' sin ligar y nada unificaria con el.
        retorno = type_service.substitute(symbol.type, mapa) if mapa \
            else symbol.type
        if mapa:
            expected = tuple(type_service.substitute(t, mapa) for t in expected)
            # las COTAS, despues de ligar: el error dice desde que argumento
            # se dedujo el tipo que no las cumple
            self._check_bounds(symbol, mapa, node, _call_name(node, symbol),
                               origins)
            self._record_instance(symbol, mapa, node)
        self._check_args(symbol.name, node, expected, arg_types)
        return retorno

    def _missing_type_arguments(self, symbol: Symbol, node: ast.Call,
                                mapa: dict) -> frozenset:
        """Los parametros de tipo que la llamada NO escribio ni se dedujeron,
        si la firma habla de ellos (en un parametro o en el retorno).

        Vacio si no falta nada: la llamada los escribio (``make<int>(4)``;
        si escribio otro numero, ``SEM027`` ya lo dijo) o se dedujeron todos
        de los argumentos (``primero(1)``, ``func.map(&v, f)``)."""
        if not symbol.type_params or node.type_args:
            return frozenset()
        unbound = frozenset(p for p in symbol.type_params if p not in mapa)
        if not unbound:
            return frozenset()
        firma = tuple(symbol.param_types or ()) + (symbol.type,)
        if not any(type_service.mentions_param(t, unbound) for t in firma):
            return frozenset()
        return unbound

    def _check_partial_call(self, symbol: Symbol, node: ast.Call, mapa: dict,
                            unbound: frozenset,
                            arg_types: list) -> Optional[Type]:
        """Faltan argumentos de tipo que no se pueden deducir (AST007).

        Antes la firma se comparaba con sus ``T`` sin ligar y salia un
        ``AST006`` por argumento ("se esperaba 'vector.Vector<T> ptr'") mas
        otro al usar el resultado: tres errores que no decian lo que faltaba.
        Ahora sale UNO, en la llamada, con lo que no se pudo deducir y por
        que (un parametro que solo aparece en el retorno, uno del que solo
        llega un ``null``, un argumento con otra forma). Los argumentos que
        no dependen de lo que falta se siguen comprobando."""
        name = _call_name(node, symbol)
        params = symbol.param_types or ()
        reasons = [self._undeduced_reason(param, params, symbol.type, node,
                                          arg_types)
                   for param in sorted(unbound, key=symbol.type_params.index)]
        written = ", ".join(format_type(mapa[p]) if p in mapa else p
                            for p in symbol.type_params)
        self.ctx.error(ASTError.CannotInferTypeError(
            f"no se pueden deducir los argumentos de tipo de '{name}' "
            f"(<{', '.join(symbol.type_params)}>): {'; '.join(reasons)}. "
            f"Escribelos TODOS en la llamada: '{name}<{written}>(...)' con los "
            f"tipos concretos. {_DEDUCTION_RULE}",
            line=node.ln, column=node.col,
        ))
        if len(node.args) != len(params):
            self.ctx.error(SemanticError.CallArityError(
                f"'{symbol.name}' espera {len(params)} argumento(s), "
                f"recibe {len(node.args)}",
                line=node.ln, column=node.col,
            ))
            return None
        known = frozenset(i for i, t in enumerate(params)
                          if not type_service.mentions_param(t, unbound))
        expected = tuple(type_service.substitute(t, mapa) if mapa else t
                         for t in params)
        self._check_args(symbol.name, node, expected, arg_types, only=known)
        if type_service.mentions_param(symbol.type, unbound):
            return None
        return type_service.substitute(symbol.type, mapa) if mapa \
            else symbol.type

    def _bind_method_params(self, method: Symbol, node: ast.Call, mapa: dict,
                            origins: dict, arg_types: list,
                            name: str) -> bool:
        """Los parametros de tipo PROPIOS de un metodo generico (``fn
        map<U>(...)`` dentro de ``@impl Caja<T>``): escritos
        (``c.map<str>(f)``) o deducidos de los argumentos, con las mismas
        reglas que una funcion. Los del tipo (``T``) ya los dio el receptor.

        Completa ``mapa``/``origins`` en sitio. ``False`` si la deduccion
        fallo (``AST007`` ya dicho). Si falta alguno que no se pudo deducir
        lo dice ``AST007`` aqui y la llamada sigue con lo que se sabe (sus
        argumentos se comparan solo donde no dependen de el)."""
        own = method.type_params
        written = self.types.bind_call(node, method)
        if not own:
            return True     # 'v.push<int>(1)' ya es SEM027 (no es generico)
        if written:
            mapa.update(zip(own, written))
            return True
        declared = tuple(method.param_types or ())[1:]
        deduced, deduced_origins, failed = self._deduce(
            own, declared, node, arg_types, name)
        if failed:
            return False
        mapa.update(deduced)
        origins.update(deduced_origins)
        missing = [p for p in own if p not in mapa and (
            type_service.mentions_param(method.type, frozenset({p}))
            or any(type_service.mentions_param(t, frozenset({p}))
                   for t in declared))]
        if missing:
            reasons = [self._undeduced_reason(p, declared, method.type, node,
                                              arg_types) for p in missing]
            self.ctx.error(ASTError.CannotInferTypeError(
                f"no se pueden deducir los argumentos de tipo del metodo "
                f"'{name}' (<{', '.join(own)}>): {'; '.join(reasons)}. "
                f"Escribelos TODOS en la llamada: '{name}<...>(...)'. "
                f"{_DEDUCTION_RULE}",
                line=node.ln, column=node.col,
            ))
        return True

    def _check_method_args(self, name: str, node: ast.Call, method: Symbol,
                           declared: tuple, mapa: dict,
                           arg_types: list) -> None:
        """ARIDAD (``SEM008``) y TIPO (``AST006``) de los argumentos de
        ``x.metodo(...)``, sin el receptor.

        Antes una llamada a un metodo solo comprobaba la propiedad
        (``move``): ``v.push("hola")`` sobre un ``Vector<int>``,
        ``v.push(1, 2)`` o ``v.sort_by(f)`` con una ``f`` de otro tipo
        compilaban y fallaban (o no) al ejecutar.

        Conservador como el resto de la pasada: un parametro que nombra un
        parametro de tipo del dueño que el mapa NO liga (el receptor llego
        sin argumentos conocidos) no se compara, porque compararlo con su
        ``T`` crudo seria un falso positivo. La propiedad la sigue mirando
        el llamador (no se repite aqui)."""
        if len(node.args) != len(declared):
            self.ctx.error(SemanticError.CallArityError(
                f"'{name}' espera {len(declared)} argumento(s), "
                f"recibe {len(node.args)}",
                line=node.ln, column=node.col,
            ))
            return
        receptor = _core(method.param_types[0]) if method.param_types else None
        propios = {a.name for a in (receptor.args if receptor is not None
                                    and receptor.kind is TypeKind.NOMINAL
                                    else ())
                   if a.kind is TypeKind.NOMINAL and not a.args and a.name}
        # ...y los PROPIOS de un metodo generico que no se pudieron deducir
        propios |= set(method.type_params or ())
        sin_ligar = frozenset(propios - set(mapa or {}))
        for index, (arg, declarado, arg_type) in enumerate(
                zip(node.args, declared, arg_types), start=1):
            if type_service.mentions_param(declarado, sin_ligar):
                continue
            esperado = type_service.substitute(declarado, mapa) if mapa                 else declarado
            ln = getattr(arg, "ln", node.ln)
            col = getattr(arg, "col", node.col)
            if _is_null_literal(arg):
                if not type_service.unify_literal_null(esperado):
                    self.ctx.error(ASTError.TypeMismatchError(
                        f"argumento {index} de '{name}': 'null' no es "
                        f"asignable a '{esperado!r}' (no es nullable)",
                        line=ln, column=col,
                    ))
            elif not self._accepts_value(
                    esperado, arg, arg_type,
                    lambda e, i=index - 1: node.args.__setitem__(i, e)):
                self.ctx.error(ASTError.TypeMismatchError(
                    f"argumento {index} de '{name}': se esperaba "
                    f"'{esperado!r}', se encontró '{arg_type!r}'"
                    f"{self._suggestion(esperado, arg_type)}",
                    line=ln, column=col,
                ))

    def _check_args(self, name: str, node: ast.Call, expected,
                    arg_types: list, only: Optional[frozenset] = None) -> None:
        """Aridad y cada argumento contra su parametro, ya sustituido.

        La comparten la llamada directa y la llamada a traves de un VALOR
        funcion: es la misma pregunta, y que tuvieran dos respuestas es como
        un argumento con destructor acabaria pasando sin 'move' por una de
        las dos vias. ``only`` (indices desde 0) limita la comprobacion a esos
        argumentos: los demas dependen de un parametro de tipo sin ligar
        (``_check_partial_call``), y la aridad ya se comprobo."""
        if only is None and len(node.args) != len(expected):
            self.ctx.error(SemanticError.CallArityError(
                f"'{name}' espera {len(expected)} argumento(s), "
                f"recibe {len(node.args)}",
                line=node.ln, column=node.col,
            ))
            return
        for index, (arg, param_type, arg_type) in enumerate(
                zip(node.args, expected, arg_types), start=1):
            if only is not None and index - 1 not in only:
                continue
            ln = getattr(arg, "ln", node.ln)
            col = getattr(arg, "col", node.col)
            if _is_null_literal(arg):
                if not type_service.unify_literal_null(param_type):
                    self.ctx.error(ASTError.TypeMismatchError(
                        f"argumento {index} de '{name}': 'null' no es "
                        f"asignable a '{param_type!r}' (no es nullable)",
                        line=ln, column=col,
                    ))
            elif not self._accepts_value(
                    param_type, arg, arg_type,
                    lambda e, i=index - 1: node.args.__setitem__(i, e)):
                self.ctx.error(ASTError.TypeMismatchError(
                    f"argumento {index} de '{name}': se esperaba "
                    f"'{param_type!r}', se encontró '{arg_type!r}'"
                    f"{self._suggestion(param_type, arg_type)}",
                    line=ln, column=col,
                ))
            else:
                # 'param_type' ya esta SUSTITUIDO: un 'T' instanciado con un
                # tipo con destructor tambien exige 'move', y un temporal
                # pasado ahi ya tiene dueño. Sin esto, 'hace<R>(R{...})'
                # destruia el temporal al terminar la sentencia aunque el
                # generico lo hubiera guardado (y 'hace<R>(r)' dejaba DOS
                # dueños).
                self._transferred_argument(name, index, arg, param_type)
