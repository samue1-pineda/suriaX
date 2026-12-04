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
        # dentro de una lambda, 'return' devuelve DE LA LAMBDA (su retorno
        # escrito), no de la funcion que la contiene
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
        # ...y si POSEE recursos, quien lo tenia deja de ser su dueno: sin
        # esto el drop del bloque destruiria lo que el llamador acaba de
        # recibir. Solo cuando posee: devolver un 'int' no transfiere nada.
        node.transfers = type_service.owns_resources(
            value_type, self.ctx.scope, self.ctx.table)
        genericos = self._generic_params()
        if genericos and not _is_pointer(value_type)                 and type_service.mentions_param(value_type, genericos)                 and self._borrow_of(node.value) is None:
            # un 'T' PROPIO se destruye por su tipo al cerrar el ambito:
            # devolverlo lo cede igual, o se destruiria lo que el llamador
            # recibe. Uno PRESTADO (lo que liga un 'case' sobre un puntero, un
            # campo por un puntero) no es de esta funcion: se devuelve una
            # COPIA (abajo, '_record_copy'), y cederlo vaciaba al dueno
            node.transfers = True
        self._no_borrow_surrender(node.value, value_type, "return")
        self._no_owned_global_copy(node.value, value_type, "return")
        genericos = self._generic_params()
        if genericos and type_service.mentions_param(value_type, genericos) \
                and not _is_pointer(value_type) \
                and self._borrow_of(node.value) is not None:
            # devolver lo que es de otro (un campo por un puntero, un
            # elemento de un bloque) entrega una COPIA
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
            # el mismo punto que las demas posiciones de escritura: un literal
            # que cabe en un 'byte' o en un 'dt.int8' se devuelve sin 'cast'
            self.ctx.error(ASTError.InvalidReturnTypeError(
                f"se devuelve '{value_type!r}' pero la función declara '{expected!r}'",
                line=node.ln, column=node.col,
            ))
