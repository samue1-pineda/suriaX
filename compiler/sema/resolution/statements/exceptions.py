"""throw, try y catch."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from ...symbol_table import ScopeKind, Symbol, SymbolKind
from ..constants import _ERROR


class ExceptionsMixin:
    __slots__ = ()

    def _stmt_throw(self, node: ast.ThrowStmt) -> None:
        """``throw x;``: cualquier tipo; cede ``x`` con un ``move`` implícito
        si es un local con destructor. Prohibido en un ``__free__``."""
        tipo = self.visit_expr(node.value)
        fn = self.ctx.current_fn
        if fn is not None and fn.specifier == "hook" and fn.name == "__free__":
            # un destructor no lanza (como en C++); lo indirecto es RT021
            self.ctx.error(SemanticError.ThrowInDestructorError(
                "'throw' dentro de un __free__: un destructor nunca puede "
                "lanzar (si ya hay un throw subiendo, habria dos a la vez). "
                "Si liberar puede fallar, registra el fallo y termina el "
                "__free__ normalmente",
                line=node.ln, column=node.col,
            ))
        # 'throw r;' cede 'r' como 'return r;': el 'move' lo inserta el compilador
        self._no_borrow_surrender(node.value, tipo, "throw")
        self._no_owned_global_copy(node.value, tipo, "throw")
        if self._is_owned_local(node.value, tipo):
            movido = ast.MoveExpr(ln=node.value.ln, col=node.value.col,
                                  operand=node.value,
                                  azucar="throw cede el valor: 'move' implicito")
            movido.restype = tipo
            node.value = movido
        # el dueño es el 'catch' que lo atrape
        self._has_owner(node.value)

    def _stmt_try(self, node: ast.TryStmt) -> None:
        self._stmt_block(node.try_block)
        for clausula in node.catches:
            self._stmt_catch(clausula)
        if node.finally_block is not None:
            self._stmt_block(node.finally_block)

    def _stmt_catch(self, node: ast.CatchClause) -> None:
        """``catch ([tipo] nombre) { ... }``: el binding vive en su bloque,
        con el tipo escrito o, si no hay, ``error`` (desconocido)."""
        if node.restype is not None:
            self.types.bind(node)
        self.ctx.push_scope(ScopeKind.BLOCK, f"catch @{node.ln}")
        symbol = Symbol(name=node.name, kind=SymbolKind.VAR, ln=node.ln,
                        col=node.col, type=node.restype or _ERROR,
                        mutable=False)
        self._writable_bindings.add(id(symbol))
        self.ctx.scope.define_value(symbol)
        if self.locals is not None:
            self.locals[node.name] = symbol
        self._visit_statements(node.block.statements)
        self._unreachable_after_exit(node.block.statements)
        # el binding incluido, si posee
        self._annotate_drops(node.block)
        self._pop_scope()

    def _without_handler(self, node, clase: str) -> None:
        """Reporta un nodo que esta pasada no sabe recorrer (defecto interno)."""
        self.ctx.error(SemanticError.MissingHandlerError(
            f"{clase} '{node.__class__.__name__}' sin handler en la resolución "
            f"de scopes: sus nombres no se resolvieron y su tipo no se anotó. "
            f"Es un fallo del compilador, no del programa — añade su entrada "
            f"en el despacho de 'scope_resolver'",
            line=getattr(node, "ln", None), column=getattr(node, "col", None),
        ))
