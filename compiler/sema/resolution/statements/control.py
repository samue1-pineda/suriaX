"""if, while, la condición y expect."""

from __future__ import annotations

from compiler.errors import ASTError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import TypeKind
from ... import type_service


class ControlMixin:
    __slots__ = ()

    def _stmt_if(self, node: ast.IfStmt) -> None:
        self._condition(node.condition, "'if'")
        self._stmt_block(node.then_block)
        if node.else_branch is not None:
            if isinstance(node.else_branch, ast.IfStmt):
                self._stmt_if(node.else_branch)
            else:
                self._stmt_block(node.else_branch)

    def _stmt_while(self, node: ast.WhileStmt) -> None:
        self._condition(node.condition, "'while'")
        self._stmt_block(node.body)

    def _condition(self, expr, donde: str) -> None:
        """La condicion de un ``if``/``while`` tiene que ser ``bool``.

        suriaX no tiene VERACIDAD: un ``int`` no es "verdadero si no es cero"
        y una cadena no es "verdadera si no esta vacia". Aceptar ``if (1)``
        era una coercion implicita, justo lo que el lenguaje prohibe en todos
        los demas sitios ('cast<T>(x)' es la unica via de conversion), y las
        consecuencias eran visibles: el frontend lo aceptaba, el interprete lo
        ejecutaba con la veracidad de Python y el target web lo rechazaba
        porque WASM exige un i32 en la condicion. Tres respuestas para el mismo
        programa.

        Tipo desconocido: permisivo, como el resto del frontend (cero falsos
        positivos).
        """
        tipo = self.visit_expr(expr)
        if tipo is None or type_service.es_desconocido(tipo):
            return
        if tipo.kind is TypeKind.BOOL:
            return
        self.ctx.error(ASTError.TypeMismatchError(
            f"la condicion de {donde} es de tipo '{tipo!r}', y tiene que ser "
            "'bool': en suriaX un valor no es verdadero por no ser cero. "
            "Escribe la comparacion ('x != 0')",
            line=getattr(expr, "ln", 0), column=getattr(expr, "col", 0),
        ))

    def _stmt_expect(self, node: ast.ExpectStmt) -> None:
        """``expect (condicion) [bloque]``: la condicion es ``bool``, por lo
        mismo que la de un ``if`` (sin veracidad)."""
        self._condition(node.condition, "'expect'")
        if node.body is not None:
            self._stmt_block(node.body)
