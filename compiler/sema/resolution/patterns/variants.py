"""La variante que nombra un patrón."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type
from typing import Optional
from ...symbol_table import Symbol, SymbolKind


class VariantsMixin:
    __slots__ = ()

    def _pattern_variant(self, patron, enum: Symbol) -> Optional[str]:
        """Nombre de la variante de ``enum`` que cubre ``patron`` (``Color.ROJO``,
        ``ROJO``, ``Nodo.Literal(n)``, ``fig.Figura.Nada``), o ``None``."""
        if isinstance(patron, ast.Call):
            patron = patron.callee
        if isinstance(patron, ast.MemberAccess):
            if self._enum_by_path(patron.obj) is enum \
                    and patron.member in enum.members:
                return patron.member
            return None
        if isinstance(patron, ast.Identifier) and patron.name in enum.members:
            # puede ser una variable que tapa la variante
            simbolo = self.ctx.scope.resolve_value(patron.name)
            if simbolo is not None and simbolo.kind is SymbolKind.ENUM_ITEM:
                return patron.name
        return None

    def _named_variant(self, callee) -> Optional[Symbol]:
        """El ``Symbol`` (de la instancia) de la variante con payload que
        nombra ``callee`` (``Nodo.Literal`` o ``Literal``), o ``None``."""
        simbolo = None
        base = None
        if isinstance(callee, ast.MemberAccess):
            base = self._enum_by_path(callee.obj)
            if base is not None and base.members:
                simbolo = base.members.get(callee.member)
        elif isinstance(callee, ast.Identifier):
            simbolo = self.ctx.scope.resolve_value(callee.name)
        if simbolo is not None and simbolo.kind is SymbolKind.ENUM_ITEM \
                and simbolo.param_types:
            return self._variant_instance(simbolo, base, callee)
        return None

    def _construct_variant(self, node: ast.Call,
                            variante: Symbol) -> Optional[Type]:
        """``Nodo.Literal(5)``: se comprueba como una llamada y devuelve el tipo del enum."""
        arg_types = [self.visit_expr(arg) for arg in node.args]
        self._check_call(variante, node, arg_types)
        for arg in node.args:
            self._has_owner(arg)  # el payload es del valor construido
        return variante.type
