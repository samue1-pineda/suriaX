"""Celdas: la celda de una ruta, de un local, de un elemento o de un campo."""

from __future__ import annotations

from typing import Any, Optional
from ..enviroment.environment import Frame
from ..errors import IndexOutOfRangeError, NotIndexableError, NullDereferenceError, UnsupportedNodeError
from ..memory.block import Block
from ..memory.pointer import Cell, CellState, Pointer
from ..values import StructValue, format_value


class CellsMixin:
    __slots__ = ()

    def _cell_of_path(self, frame: Frame, path) -> Optional[Cell]:
        """La celda al final de ``path``, o ``None`` si algo por el camino ya no está vivo.

        Nunca llama a ``read()``: corre dentro de un ``finally`` y una
        excepción aquí taparía la que venía en curso.
        """
        cell = frame.cells.get(path[0])
        for campo in path[1:]:
            if cell is None or cell.state is not CellState.LIVE:
                return None
            valor = cell.value
            if not isinstance(valor, StructValue):
                return None
            cell = valor.fields.get(campo)
        if cell is None or cell.state is not CellState.LIVE:
            return None
        return cell

    @staticmethod
    def _pointee(value: Any, *, ln: int, col: int) -> Any:
        """Lo que hay detrás de un ``E ptr`` (deref implícito de ``match`` y ``.campo``).

        Un ``E ptr`` es el préstamo de una celda o un bloque de ``mem.reserve``,
        cuyo valor es su elemento 0.
        """
        if isinstance(value, Pointer):
            return value.deref(ln=ln, col=col)
        if isinstance(value, Block):
            return value.element(0, ln=ln, col=col).read(ln=ln, col=col)
        return value

    def _local_path(self, expr, frame: Frame) -> Optional[Cell]:
        """La celda de una ruta estática (``a`` o ``a.b.c``) cuya raíz es local a esta llamada, o ``None``.

        Una global se presta, no se entrega: moverla la dejaría inservible.
        """
        partes = []
        nodo = expr
        while True:
            which = nodo.WhichOneof("node")
            if which == "identifier":
                partes.append(nodo.identifier.name)
                break
            if which != "member":
                return None
            partes.append(nodo.member.member)
            nodo = nodo.member.obj
        partes.reverse()
        cell = self._local_cell(frame, partes[0])
        for campo in partes[1:]:
            if cell is None or cell.state is not CellState.LIVE:
                return None
            valor = cell.value
            if not isinstance(valor, StructValue):
                return None
            cell = valor.fields.get(campo)
        return cell

    def _local_cell(self, frame: Frame, name: str):
        """La celda de ``name`` si vive en esta llamada, no en el frame global."""
        globales = self.unit.globals_frame if self.unit is not None else None
        actual = frame
        while actual is not None and actual is not globales:
            cell = actual.cells.get(name)
            if cell is not None:
                return cell
            actual = actual.parent
        return None

    def _element_cell(self, base: Any, index: Any, *, ln: int, col: int) -> Cell:
        """Celda del elemento ``base[index]`` de un :class:`Block`, o de un puntero a una celda (solo ``[0]``)."""
        if isinstance(base, Block):
            return base.element(index, ln=ln, col=col)
        if isinstance(base, Pointer):
            block = base.deref(ln=ln, col=col)
            if isinstance(block, Block):  # puntero al bloque reservado
                return block.element(index, ln=ln, col=col)
            if index == 0:  # puntero a una sola celda: solo [0]
                return base.cell
            raise IndexOutOfRangeError(
                f"índice {index!r} sobre un puntero a una sola celda "
                "(solo [0] es válido)", ln=ln, col=col)
        if base is None:
            raise NullDereferenceError(
                f"indexación '[{index!r}]' sobre null", ln=ln, col=col)
        raise NotIndexableError(
            f"'{format_value(base)}' no es indexable (usa un bloque de "
            "__reserve__)", ln=ln, col=col)

    def _field_cell(self, base: Any, field: str, *, ln: int, col: int) -> Cell:
        """Celda del campo ``base.field``, desreferenciando punteros (``s.text`` con ``s: String ptr``)."""
        base = self._pointee(base, ln=ln, col=col)
        if base is None:
            raise NullDereferenceError(
                f"acceso a '.{field}' sobre null", ln=ln, col=col,
            )
        if isinstance(base, StructValue):
            cell = base.fields.get(field)
            if cell is None:
                raise UnsupportedNodeError(
                    f"'{base.type_name}' no tiene campo '{field}'",
                    ln=ln, col=col,
                )
            return cell
        raise UnsupportedNodeError(
            f"acceso a miembro '.{field}' sobre {format_value(base)}",
            ln=ln, col=col,
        )
