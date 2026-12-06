"""La asignación."""

from __future__ import annotations

from typing import Any
from ..enviroment.environment import Frame
from ..errors import UnsupportedNodeError


class AssignmentMixin:
    __slots__ = ()

    def _expr_assignment(self, expr, frame: Frame) -> Any:
        node = expr.assignment
        # un struct es un valor: asignarlo lo copia, como ligarlo con 'var'
        value = self._bound_value(node.value, self.eval_expr(node.value, frame))
        target = node.target
        which = target.WhichOneof("node")
        if which == "identifier":
            cell = frame.lookup(target.identifier.name, ln=expr.ln, col=expr.col)
            if node.drops_old:
                self._old_value_dies(cell, expr)
            cell.write(value, ln=expr.ln, col=expr.col)
            return value
        if which == "member":
            base = self.eval_expr(target.member.obj, frame)
            cell = self._field_cell(base, target.member.member,
                                    ln=expr.ln, col=expr.col)
            if node.drops_old:
                self._old_value_dies(cell, expr)
            cell.write(value, ln=expr.ln, col=expr.col)
            return value
        if which == "index":
            base = self.eval_expr(target.index.obj, frame)
            idx = self.eval_expr(target.index.index, frame)
            # un tipo nominal con __index_set__ (o un puntero a él) despacha
            # al hook; un bloque es indexado crudo
            despacho = self._index_hook(base, self._index_set_kind,
                                              ln=expr.ln, col=expr.col)
            if despacho is not None:
                bound, receptor = despacho
                self.call_function(bound[0], bound[1], [receptor, idx, value],
                                   ln=expr.ln, col=expr.col)
                return value
            cell = self._element_cell(base, idx, ln=expr.ln, col=expr.col)
            if node.drops_old:
                self._old_value_dies(cell, expr)
            cell.write(value, ln=expr.ln, col=expr.col)
            return value
        raise UnsupportedNodeError(
            f"asignación a '{which}' sin soporte de ejecución",
            ln=expr.ln, col=expr.col,
        )
