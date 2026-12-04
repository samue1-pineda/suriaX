"""move y free como sentencias."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import TypeKind, core_nominal_name, unwrap
from ...hooks import HookKind
from ..node_utils import _name_text


class MemoryStmtMixin:
    __slots__ = ()

    def _stmt_move(self, node: ast.MoveStmt) -> None:
        tipo = self.visit_expr(node.target)
        if self._captured_read_only(node.target, "mover", node):
            return
        self._no_borrow_surrender(node.target, tipo, "move")

    def _stmt_free(self, node: ast.FreeStmt) -> None:
        target_type = self.visit_expr(node.target)
        if self._captured_read_only(node.target, "liberar", node):
            return
        # 'free' opera sobre MEMORIA REFERENCIADA: exige un puntero. Con
        # tipo desconocido se deja pasar (permisivo, el MIR verifica).
        unwrapped = unwrap(target_type, TypeKind.NULLABLE)
        if unwrapped is not None and unwrapped.kind is not TypeKind.POINTER:
            # La salida es '&': 'free' libera lo que hay DETRAS de un
            # puntero, y a un lvalue se le puede tomar la direccion. Sin
            # decirlo, el caso mas comun —el '__free__' de un contenedor
            # soltando su propio campo— parecia imposible y el campo se
            # quedaba sin liberar, en silencio.
            escrito = _name_text(node.target)
            como = f"'free &{escrito};'" if escrito else "'free &<lvalue>;'"
            self.ctx.error(SemanticError.InvalidFreeTargetError(
                f"'free' sobre un valor de tipo '{target_type!r}' "
                f"(se requiere 'T ptr'): toma su direccion, {como}",
                line=node.ln, column=node.col,
            ))
            return
        # despacho de '__free__': se hace AQUI (donde el tipo del target ya
        # esta resuelto) y no en memory_check, que trabaja solo con identidad
        # de simbolos — mismo argumento de costo cero que la mutabilidad.
        owner = core_nominal_name(target_type)
        if owner is not None:
            node.hook = self.ctx.table.lookup_hook(owner, HookKind.FREE)
