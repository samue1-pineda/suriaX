"""Marcar un valor como movido o liberado, y saber si ya no es suyo."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from .paths import _ancestor_end, _path
from .state import MOVIDO, _Fin, _Muertos


class MarksMixin:
    __slots__ = ()

    def _no_longer_owned(self, path: str, fin: _Fin, operacion: str, nodo) -> None:
        r"""Reporta una operacion sobre un valor que su dueno ya solto.

        QUE codigo se emite lo decide el MOTIVO por el que murio, no la
        operacion que lo encontro: usar algo movido y usar algo liberado son
        problemas distintos y se arreglan distinto (uno se recupera del nuevo
        dueno, el otro no se recupera). La operacion solo decide si ademas es
        un DOBLE de lo mismo, que merece su propio mensaje:

            operacion \ motivo   movido            liberado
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

    # ------------------------------------------------------------------ #
    # expresiones: toda lectura de un valor ya soltado es un error
    # ------------------------------------------------------------------ #
    def _mark_moved(self, target, node, muertos: _Muertos) -> None:
        """Anota que ``target`` dejó de pertenecer a quien lo nombraba.

        Lo comparten la sentencia (``move x;``) y la expresión
        (``var b = move x;``): las dos transfieren, y que use-after-move
        (SEM004) o doble move (SEM005) salten no puede depender de en qué
        posición se escribió el ``move``.
        """
        path = _path(target)
        if path is None:
            # 'move a[i].x' u otra forma dinámica: sus lecturas sí se
            # verifican; el tracking fino queda para el MIR.
            self.check_expr(target, muertos)
            return
        # variable completa ('x') o campo estático ('o.it'): se rastrea.
        fin = _ancestor_end(muertos, path)
        if fin is not None:
            self._no_longer_owned(path, fin, MOVIDO, node)
            return
        muertos[path] = (MOVIDO, node.ln)
        # solo la variable completa tiene un Symbol que anotar (moved_at viaja
        # al HIR); un campo movido lo rastrea solo esta pasada.
        if isinstance(target, ast.Identifier):
            symbol = self.locals.get(target.name)
            if symbol is not None:
                symbol.moved_at = node.ln
