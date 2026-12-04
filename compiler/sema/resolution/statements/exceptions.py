"""throw, try y catch."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from ...symbol_table import ScopeKind, Symbol, SymbolKind
from ..constants import _ERROR


class ExceptionsMixin:
    __slots__ = ()

    def _stmt_throw(self, node: ast.ThrowStmt) -> None:
        # 'throw expr;' valida su expresion; el tipo del valor lanzado es
        # libre (el catch lo recibe sin anotacion). El chequeo profundo de
        # que la funcion declare 'error T' queda para la Fase 3 de tipos.
        tipo = self.visit_expr(node.value)
        fn = self.ctx.current_fn
        if fn is not None and fn.specifier == "hook" and fn.name == "__free__":
            # un destructor nunca lanza (regla de C++): durante el
            # desenrollado habria DOS excepciones en vuelo y una se perderia.
            # Lo indirecto (llamar a algo que lanza) lo corta la ejecucion
            # con RT021.
            self.ctx.error(SemanticError.ThrowInDestructorError(
                "'throw' dentro de un __free__: un destructor nunca puede "
                "lanzar (si ya hay un throw subiendo, habria dos a la vez). "
                "Si liberar puede fallar, registra el fallo y termina el "
                "__free__ normalmente",
                line=node.ln, column=node.col,
            ))
        # 'throw r;' CEDE 'r' sin escribir 'move', igual que 'return r;': la
        # variable no puede volver a usarse despues, asi que el 'move' no le
        # diria nada nuevo al lector (decision del mantenedor: simplicidad).
        # El compilador lo inserta y el HIR lo muestra ('throw move r'), asi
        # que un 'throw' no es magia: es un 'move' que se ve en --emit-stage.
        # Sin esto 'r' se destruia DOS veces: al salir de su ambito y al
        # cerrar el 'catch'.
        self._no_borrow_surrender(node.value, tipo, "throw")
        self._no_owned_global_copy(node.value, tipo, "throw")
        if self._is_owned_local(node.value, tipo):
            movido = ast.MoveExpr(ln=node.value.ln, col=node.value.col,
                                  operand=node.value,
                                  azucar="throw cede el valor: 'move' implicito")
            movido.restype = tipo
            node.value = movido
        # El valor lanzado pasa al 'catch' que lo atrape (que lo destruye al
        # cerrar su bloque): un temporal ('throw R{...}') ya tiene dueño y la
        # sentencia no debe destruirlo al terminar. Sin esto se destruia DOS
        # veces, y la primera antes de que el 'catch' lo leyera.
        self._has_owner(node.value)

    def _stmt_try(self, node: ast.TryStmt) -> None:
        # 'try { ... }': scope propio del bloque protegido.
        self._stmt_block(node.try_block)
        for clausula in node.catches:
            self._stmt_catch(clausula)
        # 'finally': un bloque corriente, con su scope y sus destrucciones
        if node.finally_block is not None:
            self._stmt_block(node.finally_block)

    def _stmt_catch(self, node: ast.CatchClause) -> None:
        """``catch ([tipo] nombre) { ... }``: el binding vive SOLO en su bloque.

        Con tipo escrito, el binding vale ESE tipo y se puede usar sin
        convertirlo. Sin tipo, vale ``error`` sin envolver — que significa
        DESCONOCIDO, no un tipo concreto (ver ``type_service.es_desconocido``).
        """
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
        # Las destrucciones del bloque del 'catch' (su binding incluido, si
        # su tipo posee recursos): antes no se anotaban y cualquier valor con
        # destructor declarado dentro de un 'catch' no se destruia nunca.
        self._annotate_drops(node.block)
        self._pop_scope()

    # ------------------------------------------------------------------ #
    # expresiones (el visitor devuelve el tipo si es gratis conocerlo)
    # ------------------------------------------------------------------ #
    def _without_handler(self, node, clase: str) -> None:
        """Reporta un nodo que esta pasada no sabe recorrer (defecto interno)."""
        self.ctx.error(SemanticError.MissingHandlerError(
            f"{clase} '{node.__class__.__name__}' sin handler en la resolución "
            f"de scopes: sus nombres no se resolvieron y su tipo no se anotó. "
            f"Es un fallo del compilador, no del programa — añade su entrada "
            f"en el despacho de 'scope_resolver'",
            line=getattr(node, "ln", None), column=getattr(node, "col", None),
        ))
