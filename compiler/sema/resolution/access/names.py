"""Nombres: identificadores, cadenas de imports y tipos nombrados."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type
from typing import Optional
from ... import type_service
from ...symbol_table import Symbol, SymbolKind
from ..node_utils import _name_text
from ..type_utils import _read_only_view


class NamesAccessMixin:
    __slots__ = ()

    def _expr_identifier(self, node: ast.Identifier) -> Optional[Type]:
        symbol = self.ctx.scope.resolve_value(node.name)
        if symbol is not None:
            self.ctx.usar(symbol, node.ln, node.col)
        if symbol is None:
            self.ctx.error(SemanticError.UndefinedSymbolError(
                f"'{node.name}' no está declarado",
                line=node.ln, column=node.col,
            ))
            return None
        if symbol.kind is SymbolKind.ENUM_ITEM:
            enum = self._enum_of_item(symbol)
            if enum is not None and enum.type_params:
                self.ctx.error(SemanticError.TypeArityError(
                    f"'{node.name}' es una variante del enum GENERICO "
                    f"'{enum.name}<{', '.join(enum.type_params)}>': escribela "
                    f"con su enum y sus tipos, '{enum.name}<...>.{node.name}'",
                    line=node.ln, column=node.col,
                ))
                return None
        if symbol.kind is SymbolKind.FUNCTION:
            # el NOMBRE de una funcion usado como valor es la funcion misma, y
            # su tipo es 'fn(params) -> retorno'. Antes era su tipo de RETORNO:
            # 'var int g = doble;' compilaba y 'g + 1' era un fallo interno.
            return self._function_value(symbol, node.name, node)
        if self._borrowed_function(symbol) \
                and id(node) not in self._fn_args_pending:
            self._function_parameter_escapes(node, None)
        if self._capture_of(symbol, node.name) is not None:
            # lo que la lambda captura lo LEE: un 'ptr mutable' capturado se
            # ve como 'ptr' (no se escribe a traves de el, ni se entrega a
            # quien escribiria)
            return _read_only_view(symbol.type)
        return symbol.type

    def _import_chain_symbol(self, expr: ast.Expression) -> Optional[Symbol]:
        """Resuelve una cadena ``io.string`` / ``io`` a su símbolo IMPORT
        (submódulos incluidos), SIN reportar errores (el llamador decide).
        Devuelve ``None`` si la cadena no es de imports."""
        if isinstance(expr, ast.Identifier):
            symbol = self.ctx.scope.resolve_value(expr.name)
            if symbol is not None and symbol.kind is SymbolKind.IMPORT:
                self.ctx.usar(symbol, expr.ln, expr.col)
                return symbol
            return None
        if isinstance(expr, ast.MemberAccess):
            base = self._import_chain_symbol(expr.obj)
            if base is None or base.members is None:
                return None
            member = base.members.get(expr.member)
            return member if member is not None and member.kind is SymbolKind.IMPORT else None
        return None

    def _named_type(self, expr) -> Optional[Symbol]:
        """El ``struct``/``enum`` que NOMBRA ``expr`` (``Punto``,
        ``pt.Punto``) cuando no es un valor; ``None`` si no nombra un tipo.

        Un nombre que es valor gana (``p.x`` con una variable ``p``), igual
        que en el resto del lenguaje."""
        if isinstance(expr, ast.Identifier):
            if self.ctx.scope.resolve_value(expr.name) is not None:
                return None
            sym = self.ctx.scope.resolve_type(expr.name)
        elif isinstance(expr, ast.MemberAccess):
            written = _name_text(expr)
            if written is None:
                return None
            result = type_service.lookup_type_path(written, self.ctx.scope)
            if result.status is not type_service.TypeLookup.OK:
                return None
            sym = result.symbol
            self._import_chain_symbol(expr.obj)     # el import se USO
        else:
            return None
        if sym is None or sym.kind not in (SymbolKind.STRUCT,
                                                   SymbolKind.ENUM):
            return None
        return sym
