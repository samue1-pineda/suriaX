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
        """Resuelve una llamada; pega ``ambiguity_hint`` al primer error que
        produzca y comprueba las funciones prestadas que recibe."""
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
        """Una llamada por nombre, por miembro o a través de un valor."""
        callee = node.callee
        if isinstance(callee, ast.Identifier):
            symbol = self.ctx.scope.resolve_value(callee.name)
            if symbol is not None:
                self.ctx.usar(symbol, callee.ln, callee.col)
                arg_types = [self.visit_expr(arg) for arg in node.args]
                if symbol.kind in (SymbolKind.VAR, SymbolKind.PARAM):
                    # se llama a su valor; el restype del callee lo dice en el HIR
                    self._capture_of(symbol, callee.name)
                    callee.restype = symbol.type
                    return self._call_through_value(node, symbol.type, callee.name,
                                             arg_types)
                if symbol.kind is not SymbolKind.FUNCTION \
                        and symbol.param_types is None:
                    # un módulo, un item sin datos, un tipo: nada que llamar
                    self._not_callable(node, callee.name,
                                       f"es {_kind_text(symbol)}")
                    return None
                if symbol.kind is SymbolKind.ENUM_ITEM:
                    # 'Ok(5)' sin enum: si es genérico falta la instancia
                    symbol = self._variant_instance(symbol, None, callee)
                return self._check_call(symbol, node, arg_types)
            return self._call_hook_or_undefined(node, callee.name,
                                                node.args[0] if node.args else None,
                                                extra_args=node.args[1:])
        if isinstance(callee, ast.MemberAccess):
            return self._call_member(node, callee)
        # otro callee ('ops[0](3)'): se llama a su valor
        typ = self.visit_expr(callee)
        arg_types = [self.visit_expr(arg) for arg in node.args]
        return self._call_through_value(node, typ, _text_of(callee), arg_types)

    def _call_through_value(self, node: ast.Call, typ: Optional[Type], name: str,
                     arg_types: list) -> Optional[Type]:
        """Una llamada a través de un valor de tipo ``typ``.

        Un ``fn(...) -> R`` (también ``(fn(...) -> R)?``) se comprueba como
        una llamada directa y produce ``R``; otra cosa es ``SEM042``.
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
