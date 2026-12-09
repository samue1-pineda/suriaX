"""return."""

from __future__ import annotations

from compiler.errors import ASTError
from compiler.syntax import ast_nodes as ast
from ... import type_service
from ..constants import _VOID
from ..node_utils import _is_null_literal
from ..type_utils import _is_pointer


class ReturnMixin:
    __slots__ = ()

    def _stmt_return(self, node: ast.ReturnStmt) -> None:
        """``return``: el valor encaja con el retorno declarado (de la lambda
        abierta, si la hay) y la propiedad se transfiere o se rechaza."""
        fn = self._lambdas[-1].node if self._lambdas else self.ctx.current_fn
        expected = fn.return_restype if fn is not None else None
        if node.value is None:
            if expected is not None and expected != _VOID:
                self.ctx.error(ASTError.InvalidReturnTypeError(
                    f"'return;' sin valor en una función que devuelve '{expected!r}'",
                    line=node.ln, column=node.col,
                ))
            return
        value_type = self.visit_expr(node.value)
        self._has_owner(node.value)   # el valor pasa al llamador
        # si posee, el drop del bloque no debe destruir lo que se devuelve
        node.transfers = type_service.owns_resources(
            value_type, self.ctx.scope, self.ctx.table)
        genericos = self._generic_params()
        if genericos and not _is_pointer(value_type) \
                and type_service.mentions_param(value_type, genericos) \
                and self._borrow_of(node.value) is None:
            # un 'T' propio se cede; uno prestado se copia (abajo)
            node.transfers = True
        self._no_borrow_surrender(node.value, value_type, "return")
        self._no_owned_global_copy(node.value, value_type, "return")
        genericos = self._generic_params()
        if genericos and type_service.mentions_param(value_type, genericos) \
                and not _is_pointer(value_type) \
                and self._borrow_of(node.value) is not None:
            self._record_copy(value_type, node.value)
        self._no_local_address_return(node.value)
        if _is_null_literal(node.value):
            if not type_service.unify_literal_null(expected):
                self.ctx.error(ASTError.InvalidReturnTypeError(
                    f"'return null;' en una función que devuelve '{expected!r}' (no nullable)",
                    line=node.ln, column=node.col,
                ))
        elif not self._accepts_value(expected, node.value, value_type,
                                    lambda e: setattr(node, "value", e)):
            self.ctx.error(ASTError.InvalidReturnTypeError(
                f"se devuelve '{value_type!r}' pero la función declara '{expected!r}'",
                line=node.ln, column=node.col,
            ))
