"""Globales e imports ligados a un nombre."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from ... import collect
from ...symbol_table import SymbolKind


class GlobalDeclMixin:
    __slots__ = ()

    def bind_global_type(self, node: ast.VarDecl) -> None:
        """El tipo ESCRITO de una global, canonicalizado ANTES de resolver
        ningun cuerpo, y llevado a su ``Symbol``.

        El ``Symbol`` lo crea la pasada 1 con el tipo tal como se escribio
        (``exc.ValorInvalido`` con ``#import excepciones as exc``), y un
        cuerpo que la lee lo compara con tipos canonicos
        (``excepciones.ValorInvalido``): un falso AST006 (A01). Sin alias
        coincidian por casualidad. Se hace con las firmas, porque una funcion
        puede usar una global declarada mas abajo."""
        if node.inferido:
            return
        self.types.bind(node)
        self._globals_bound.add(id(node))
        symbol = self.ctx.scope.resolve_value(node.name)
        if symbol is not None and symbol.kind is SymbolKind.VAR \
                and symbol.ln == node.ln and symbol.col == node.col:
            symbol.type = node.restype

    def _stmt_import_binding(self, node: ast.ImportBinding) -> None:
        # import dentro de un cuerpo: mismo mecanismo que collect, sobre el
        # scope actual (el simbolo muere con el bloque).
        collect.define_import(node.name, node.source, self.ctx,
                              mutable=(node.qualifier != "const"))
