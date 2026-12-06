"""Marcar un valor como movido o liberado, y saber si ya no es suyo."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from .paths import _ancestor_end, _path
from .state import MOVIDO, _Fin, _Muertos


class MarksMixin:
    """Marcar rutas como movidas y reportar operaciones sobre lo ya soltado."""

    __slots__ = ()

    def _no_longer_owned(self, path: str, fin: _Fin, operacion: str, nodo) -> None:
        r"""Reporta una operación sobre un valor que su dueño ya soltó.

        El código lo decide el motivo; la operación solo dice si es un doble:

            operación \ motivo   movido            liberado
            leer / move          SEM004 / SEM005   SEM023
            free                 SEM004            SEM024
        """
        motivo, linea = fin
        doble = (motivo == operacion)
        if motivo is MOVIDO:
            if doble:
                self.ctx.error(SemanticError.DoubleMoveError(
                    f"'{path}' ya fue movido (línea {linea})",
                    line=nodo.ln, column=nodo.col))
            else:
                self.ctx.error(SemanticError.UseAfterMoveError(
                    f"'{path}' se movió en la línea {linea}: ya no es su valor, "
                    f"no se puede liberar desde aquí (lo libera su nuevo dueño)",
                    line=nodo.ln, column=nodo.col))
        elif doble:
            self.ctx.error(SemanticError.DoubleFreeError(
                f"'{path}' ya fue liberado (línea {linea})",
                line=nodo.ln, column=nodo.col))
        else:
            self.ctx.error(SemanticError.UseAfterFreeError(
                f"'{path}' se liberó en la línea {linea}: ya no existe",
                line=nodo.ln, column=nodo.col))

    def _mark_moved(self, target, node, muertos: _Muertos) -> None:
        """Anota que ``target`` dejó de pertenecer a quien lo nombraba
        (``move x;`` y ``var b = move x;``)."""
        path = _path(target)
        if path is None:
            # ruta dinámica ('a[i].x'): solo se verifican sus lecturas
            self.check_expr(target, muertos)
            return
        fin = _ancestor_end(muertos, path)
        if fin is not None:
            self._no_longer_owned(path, fin, MOVIDO, node)
            return
        muertos[path] = (MOVIDO, node.ln)
        # solo una variable completa tiene Symbol (moved_at viaja al HIR)
        if isinstance(target, ast.Identifier):
            symbol = self.locals.get(target.name)
            if symbol is not None:
                symbol.moved_at = node.ln
