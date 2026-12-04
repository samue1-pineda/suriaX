"""Despacho de una llamada: a una función, a un valor función o a algo que no se llama."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind, is_function
from typing import Optional
from ... import type_service
from ...extensions import format_type
from ...symbol_table import SymbolKind
from ..node_utils import _text_of
from ..type_utils import _kind_text


class CallDispatchMixin:
    __slots__ = ()

    def _call_with_hint(self, node: ast.Call) -> Optional[Type]:
        """``_expr_call`` y, si el parser dejo una explicacion de lectura
        ambigua (``dos(a < b, c > (d))``, ver ``ast.Call.ambiguity_hint``),
        se pega al PRIMER error que salga de esta llamada.

        Tambien es el unico sitio por el que pasan TODAS las llamadas, y por
        eso decide aqui donde vale una FUNCION PRESTADA (una lambda o un
        parametro de tipo funcion) como argumento: solo si la llamada la
        confirma contra un parametro escrito ``fn(...) -> R``
        (:meth:`_mark_function_args`)."""
        pending = [arg for arg in node.args if self._pending_function_arg(arg)]
        for arg in pending:
            self._fn_args_pending[id(arg)] = arg
        mark = len(self.ctx.errors)
        if not node.ambiguity_hint:
            typ = self._expr_call(node)
            if pending:
                self._check_function_args(node, pending, mark)
            return typ
        typ = self._expr_call(node)
        if pending:
            self._check_function_args(node, pending, mark)
        if len(self.ctx.errors) > mark:
            err = self.ctx.errors[mark]
            if node.ambiguity_hint not in err.message:
                err.message = f"{err.message}. {node.ambiguity_hint}"
                err.args = (err._build_message(err.message, err.loc),)
        return typ

    def _expr_call(self, node: ast.Call) -> Optional[Type]:
        callee = node.callee
        # llamada por nombre plano: 'foo(...)', 'print(x)'
        if isinstance(callee, ast.Identifier):
            symbol = self.ctx.scope.resolve_value(callee.name)
            if symbol is not None:
                self.ctx.usar(symbol, callee.ln, callee.col)
                arg_types = [self.visit_expr(arg) for arg in node.args]
                if symbol.kind in (SymbolKind.VAR, SymbolKind.PARAM):
                    # 'g(5)' con 'g' una variable: se llama a su VALOR, y lo
                    # que se comprueba es su tipo. El callee lleva ese tipo
                    # al HIR: es lo que le dice a un lector que la llamada es
                    # a traves de un valor 'fn(...) -> R'. Llamar a algo que
                    # captura una lambda es LEERLO.
                    self._capture_of(symbol, callee.name)
                    callee.restype = symbol.type
                    return self._call_through_value(node, symbol.type, callee.name,
                                             arg_types)
                if symbol.kind is not SymbolKind.FUNCTION \
                        and symbol.param_types is None:
                    # un modulo, un item de enum sin datos, un tipo: nada que
                    # llamar. Antes la llamada "devolvia" el tipo del simbolo
                    # y fallaba al ejecutar.
                    self._not_callable(node, callee.name,
                                       f"es {_kind_text(symbol)}")
                    return None
                if symbol.kind is SymbolKind.ENUM_ITEM:
                    # 'Ok(5)' pelada: si su enum es GENERICO falta la
                    # instancia (SEM027)
                    symbol = self._variant_instance(symbol, None, callee)
                return self._check_call(symbol, node, arg_types)
            return self._call_hook_or_undefined(node, callee.name,
                                                node.args[0] if node.args else None,
                                                extra_args=node.args[1:])
        # llamada por member-access: 'IO.printf(...)', 'x.print()'
        if isinstance(callee, ast.MemberAccess):
            return self._call_member(node, callee)
        # cualquier otro callee: el resultado de otra llamada, un elemento
        # ('ops[0](3)'), un parentesis. Se llama a su VALOR.
        typ = self.visit_expr(callee)
        arg_types = [self.visit_expr(arg) for arg in node.args]
        return self._call_through_value(node, typ, _text_of(callee), arg_types)

    def _call_through_value(self, node: ast.Call, typ: Optional[Type], name: str,
                     arg_types: list) -> Optional[Type]:
        """Una llamada a traves de un VALOR de tipo ``typ``.

        Si es un ``fn(...) -> R`` se comprueba EXACTAMENTE como una llamada
        directa (:meth:`_check_args`: aridad, tipos y propiedad —pasar algo
        con destructor a un parametro por valor exige ``move``—) y produce
        ``R``. Si es otra cosa, no se puede llamar (``SEM042``). Un tipo
        desconocido pasa en silencio, como en todas partes.

        ``(fn(...) -> R)?`` tambien se puede llamar: si vale ``null`` es un
        error de ejecucion, igual que leer un campo por un puntero nulo. (Se
        decidio antes de que el lenguaje desenvolviera un ``T?``; para no
        llegar a ese error, ``match`` con ``case null`` o ``f ?? g``.)
        """
        if typ is None or type_service.es_desconocido(typ):
            return None
        fn_type = typ
        while fn_type.kind is TypeKind.ERROR and fn_type.inner is not None:
            fn_type = fn_type.inner
        if fn_type.kind is TypeKind.NULLABLE and is_function(fn_type.inner):
            fn_type = fn_type.inner
        if not is_function(fn_type):
            hint = ""
            if fn_type.kind is TypeKind.POINTER and is_function(fn_type.inner):
                hint = (f"; es un PUNTERO a una funcion: llama a lo apuntado "
                         f"('{name}[0](...)')")
            self._not_callable(
                node, name,
                f"es de tipo '{format_type(typ)}', no una funcion{hint}")
            return None
        self._mark_function_args(node, fn_type.args)
        self._check_args(name, node, fn_type.args, arg_types)
        return fn_type.inner

    def _not_callable(self, node: ast.Call, name: str, what: str) -> None:
        self.ctx.error(SemanticError.NotCallableError(
            f"'{name}' no se puede llamar: {what}. Solo se llama a una "
            "funcion: declarada, un valor 'fn(...) -> R' o un metodo del tipo "
            "del receptor",
            line=node.ln, column=node.col,
        ))
