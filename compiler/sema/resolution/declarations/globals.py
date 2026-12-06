"""Globales e imports ligados a un nombre."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from ... import collect
from ...symbol_table import SymbolKind


class GlobalDeclMixin:
    __slots__ = ()

    def bind_global_type(self, node: ast.VarDecl) -> None:
        """Canonicaliza el tipo escrito de una global y lo lleva a su Symbol,
        antes de resolver ningún cuerpo."""
        if node.inferido:
            return
        self.types.bind(node)
        self._globals_bound.add(id(node))
        symbol = self.ctx.scope.resolve_value(node.name)
        if symbol is not None and symbol.kind is SymbolKind.VAR \
                and symbol.ln == node.ln and symbol.col == node.col:
            symbol.type = node.restype

    def _stmt_import_binding(self, node: ast.ImportBinding) -> None:
        # import dentro de un cuerpo: muere con el bloque
        collect.define_import(node.name, node.source, self.ctx,
                              mutable=(node.qualifier != "const"))
