"""move y free."""

from __future__ import annotations

from typing import Any
from ..enviroment.environment import Frame
from ..errors import InvalidFreeError
from ..hook.dispatch import ref_key
from ..memory.pointer import Pointer
from ..values import format_value


class MemoryOpsMixin:
    __slots__ = ()

    def _expr_move(self, expr, frame: Frame) -> Any:
        """``move x`` como EXPRESION: LEE el valor y luego invalida el origen.

        El orden importa: leer primero es lo que distingue esta forma de la
        sentencia. Una celda movida no se puede leer (``RT001``), así que
        invalidar antes se llevaría por delante el valor que hay que entregar.

        El valor se devuelve **sin copiar**: es el mismo objeto, que es
        justamente lo que significa transferirlo. Quien lo reciba lo liga tal
        cual — la copia de ``copy_on_bind`` solo aplica a lo que se comparte,
        y aquí no queda nadie con quien compartir.
        """
        target = expr.move_expr.operand
        value = self.eval_expr(target, frame)
        self._invalidate(target, frame, ln=expr.ln, col=expr.col)
        return value

    def _stmt_move(self, stmt, frame: Frame) -> None:
        self._invalidate(stmt.move_stmt.target, frame, ln=stmt.ln, col=stmt.col)

    def _stmt_free(self, stmt, frame: Frame) -> None:
        node = stmt.free_stmt
        value = self.eval_expr(node.target, frame)
        if not isinstance(value, Pointer):
            raise InvalidFreeError(
                f"'free' sobre un valor que no es puntero ({format_value(value)})",
                ln=stmt.ln, col=stmt.col,
            )
        if node.hook.owner_type:
            bound = self.image.hooks.get(ref_key(node.hook))
            # lo apuntado es un 'R?' que vale null: no hay destructor que
            # correr (A09); la celda se libera igual
            if bound is not None and value.cell.value is not None:
                self._destroy(bound, value, node.hook.owner_type,
                               ln=stmt.ln, col=stmt.col)
        value.cell.free(ln=stmt.ln, col=stmt.col)
        if self.trace:
            self.emit(f"[mem] free -> celda '{value.cell.name}'  "
                      f"{stmt.ln}:{stmt.col}")
