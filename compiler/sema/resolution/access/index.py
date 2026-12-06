"""Índices: a[i] y el tipo del índice."""

from __future__ import annotations

from compiler.errors import ASTError, SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind, core_nominal_name
from typing import Optional
from ... import type_service
from ...extensions import format_type
from ...hooks import HookKind
from ..constants import _CHAR, _INT, _NO_INDEXABLES
from ..node_utils import _is_null_literal, _text_of
from ..type_utils import _is_bare_param


class IndexAccessMixin:
    __slots__ = ()

    def _check_index_type(self, node: ast.Index, index_type: Optional[Type],
                          expected: Optional[Type], hook_name: str) -> None:
        """AST006 si el índice de ``v[i]`` no es ``expected`` (el 2.º parámetro
        del hook, sustituido, o ``int`` en un ``str``)."""
        if expected is None or index_type is None \
                or type_service.es_desconocido(index_type):
            return
        if _is_null_literal(node.index):
            ok = type_service.unify_literal_null(expected)
        else:
            ok = self._accepts_value(expected, node.index, index_type,
                                    lambda e: setattr(node, "index", e))
        if ok:
            return
        self.ctx.error(ASTError.TypeMismatchError(
            f"el indice de '{_text_of(node)}' debe ser '{expected!r}' "
            f"({hook_name}), se encontró '{index_type!r}'"
            f"{self._suggestion(expected, index_type)}",
            line=getattr(node.index, "ln", node.ln),
            column=getattr(node.index, "col", node.col),
        ))

    def _expr_index(self, node: ast.Index) -> Optional[Type]:
        """``v[i]``: nativo en ``str`` (``char``), ``__index__`` en un nominal,
        lo apuntado en un puntero; un primitivo no se indexa."""
        obj_type = self.visit_expr(node.obj)
        index_type = self.visit_expr(node.index)
        # 's[i]' es nativo, como 'len(s)'
        if obj_type is not None and obj_type.kind is TypeKind.STR:
            self._check_index_type(node, index_type, _INT,
                                   "una cadena se indexa con 'int'")
            return _CHAR
        if _is_bare_param(obj_type, self._generic_params()):
            self._unbounded_member(obj_type, "'[...]'", node)
            return None
        owner = core_nominal_name(self._canonical(obj_type)) \
            if obj_type is not None else None
        if owner is not None:
            hook = self.ctx.table.lookup_hook(owner, HookKind.INDEX)
            if hook is not None:
                mapa = self._type_map_of(hook, obj_type)
                if hook.param_types and len(hook.param_types) >= 2:
                    self._check_index_type(
                        node, index_type,
                        type_service.substitute(hook.param_types[1], mapa),
                        f"el 2.o parametro del '__index__' de '{owner}'")
                self._record_instance(hook, mapa, node)
                return type_service.substitute(hook.type, mapa)
        # indexado crudo de un bloque: 'T ptr datos' -> 'T'
        if obj_type is not None and obj_type.kind is TypeKind.POINTER \
                and obj_type.inner is not None:
            return obj_type.inner
        # un nominal sin el hook pasa: puede venir de una librería aún no vista
        if obj_type is not None and obj_type.kind in _NO_INDEXABLES:
            self.ctx.error(SemanticError.NotIndexableError(
                f"'{format_type(obj_type)}' no se puede indexar; "
                "el indexado opera sobre punteros a memoria reservada y sobre "
                "tipos que declaran '__index__'",
                line=node.ln, column=node.col,
            ))
        return None
