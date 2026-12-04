"""La variante que nombra un patrón."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type
from typing import Optional
from ...symbol_table import Symbol, SymbolKind


class VariantsMixin:
    __slots__ = ()

    def _pattern_variant(self, patron, enum: Symbol) -> Optional[str]:
        """Nombre de la variante que cubre ``patron``, o ``None`` si el
        patron no es una variante de ``enum`` que se pueda identificar.

        Cubre las tres formas en que se nombra una: cualificada
        (``Color.ROJO``), pelada (``ROJO``) y con desestructuracion
        (``Nodo.Literal(n)``).
        """
        if isinstance(patron, ast.Call):
            patron = patron.callee
        # 'Figura.Nada' o, si el enum viene de una libreria, 'fig.Figura.Nada'
        # (antes esta segunda forma era una rama "opaca" y el match sobre
        # CUALQUIER enum de libreria quedaba sin comprobar: SEM030 callaba).
        if isinstance(patron, ast.MemberAccess):
            if self._enum_by_path(patron.obj) is enum \
                    and patron.member in enum.members:
                return patron.member
            return None
        if isinstance(patron, ast.Identifier) and patron.name in enum.members:
            # un nombre pelado puede ser la variante... o una variable que la
            # tapa. Si el scope lo resuelve a otra cosa, no se sabe que cubre.
            simbolo = self.ctx.scope.resolve_value(patron.name)
            if simbolo is not None and simbolo.kind is SymbolKind.ENUM_ITEM:
                return patron.name
        return None

    def _named_variant(self, callee) -> Optional[Symbol]:
        """El ``Symbol`` de la variante que nombra ``callee``, si lo es.

        Cubre las dos formas de nombrarla: cualificada (``Nodo.Literal``) y
        pelada (``Literal``), que es como viven tambien en el namespace de
        valores. Solo devuelve algo para variantes CON payload: una variante
        unidad es un entero y no se invoca.
        """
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
        """``Nodo.Literal(5)``: verifica la llamada al CONSTRUCTOR y devuelve
        el tipo del enum. La verificacion es la de cualquier llamada — una
        variante con payload tiene exactamente la forma de una funcion."""
        arg_types = [self.visit_expr(arg) for arg in node.args]
        self._check_call(variante, node, arg_types)
        for arg in node.args:
            self._has_owner(arg)  # el payload pasa a ser del valor construido
        return variante.type
