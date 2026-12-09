"""Comparaciones y qué se ordena."""

from __future__ import annotations

from compiler.errors import ASTError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type, TypeKind
from typing import Optional
from ...context import SemanticContext
from ... import type_service
from ...hooks import HookKind
from ...symbol_table import SymbolKind
from ..constants import _ORD
from ..type_utils import _comparable, _is_bare_param, opaque_error_use


class ComparisonMixin:
    ctx: SemanticContext   # lo pone ScopeResolver

    __slots__ = ()

    def _comparison(self, node: ast.BinaryOp, left, right) -> None:
        """Una comparación entre dos valores del mismo tipo (módulo ``?``,
        ``error`` y ``mutable``). Ordenar exige un tipo ordenable; sobre un
        parámetro de tipo sin ``Ord`` se anota y decide cada instancia."""
        if left is None or right is None or type_service.es_desconocido(left) \
                or type_service.es_desconocido(right):
            return
        for side in (left, right):
            opaque = opaque_error_use(side, f"la comparación '{node.operator}'", node)
            if opaque is not None:
                self.ctx.error(opaque)
                return
        a, b = _comparable(left), _comparable(right)
        if a != b:
            self.ctx.error(ASTError.TypeMismatchError(
                f"comparación '{node.operator}' entre tipos distintos "
                f"('{left!r}' y '{right!r}'): no hay conversiones implícitas; "
                "convierte uno con 'cast<T>(...)'",
                line=node.ln, column=node.col,
            ))
            return
        if node.operator not in ("<", "<=", ">", ">="):
            return
        if _is_bare_param(a, self._generic_params()):
            # con 'T: Ord' cada instancia ya lo cumplió en su llamada
            if not self._has_bound(a.name, _ORD):
                self._record_ordering(a, node)
        elif not self._orderable(a):
            self.ctx.error(ASTError.TypeMismatchError(
                f"'{node.operator}' no ordena valores de tipo '{left!r}': "
                "se ordenan números, caracteres, cadenas, bytes y enums sin "
                "datos; un tipo propio se ordena declarando "
                f"'hook fn __cmp__({a!r} ptr a, {a!r} ptr b) -> int'"
                if a.kind is TypeKind.NOMINAL else
                f"'{node.operator}' no ordena valores de tipo '{left!r}': "
                "se ordenan números, caracteres, cadenas, bytes y enums sin "
                "datos",
                line=node.ln, column=node.col,
            ))
            return
        # null no es menor ni mayor que nada
        for lado in (left, right):
            while lado.kind is TypeKind.ERROR and lado.inner is not None:
                lado = lado.inner
            if lado.kind is TypeKind.NULLABLE:
                self.ctx.error(ASTError.TypeMismatchError(
                    f"'{node.operator}' no ordena un '{lado!r}': puede valer "
                    "null, y null no es menor ni mayor que nada",
                    line=node.ln, column=node.col,
                ))
                return

    def _orderable(self, t: Optional[Type]) -> bool:
        """¿Los valores de ``t`` se ordenan con ``<``? Primitivos con orden,
        enums sin datos y nominales con ``__cmp__``; un tipo no resuelto, sí."""
        if t is None or type_service.es_desconocido(t):
            return True
        if t.kind in (TypeKind.INT, TypeKind.FLOAT, TypeKind.CHAR,
                      TypeKind.STR, TypeKind.BYTE):
            return True
        if t.kind is not TypeKind.NOMINAL:
            return False
        simbolo = self._nominal_symbol(t)
        if simbolo is None:
            return True
        if simbolo.kind is SymbolKind.ENUM and not any(
                m.param_types for m in (simbolo.members or {}).values()):
            return True
        return self._type_hook(t, HookKind.CMP) is not None
