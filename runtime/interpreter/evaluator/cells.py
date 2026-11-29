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
        """La celda al final de ``path``, o ``None`` si algo por el camino ya
        no esta vivo.

        Comprueba el estado a CADA paso y nunca llama a ``read()``: esto corre
        dentro de un ``finally``, asi que una excepcion aqui taparia la que
        venia en curso (un 'throw' del programa, por ejemplo). Los estados no
        son un error — son la respuesta: si el valor ya se movio o se libero,
        no hay nada que destruir.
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
        """Lo que hay DETRAS de un ``E ptr``: el deref implicito de ``match``
        y de ``.campo``.

        Un ``E ptr`` tiene dos formas en ejecucion: el prestamo de una celda
        (``&x``, ``&b[0]``) y un BLOQUE de ``mem.reserve``. El bloque es su
        elemento 0, igual que ``&b[0]``: antes solo se seguia el prestamo, y un
        ``match`` sobre un nodo reservado con ``mem`` no entraba en ninguna
        rama ni decia nada (un arbol calculaba 0)."""
        if isinstance(value, Pointer):
            return value.deref(ln=ln, col=col)
        if isinstance(value, Block):
            return value.element(0, ln=ln, col=col).read(ln=ln, col=col)
        return value

    def _local_path(self, expr, frame: Frame) -> Optional[Cell]:
        """La celda de una ruta ESTATICA (``a`` o ``a.b.c``) cuya raiz es un
        binding de esta llamada, o ``None``.

        Exigir que la raiz sea local no es un detalle: marcar como movida la
        celda de una global la dejaria inservible para el resto del programa.
        Una global se presta, no se entrega.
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
        """La celda de ``name`` si vive en ESTA llamada, no en el frame global.

        La distincion importa: marcar una global como movida al devolverla la
        dejaria inservible para el resto del programa."""
        globales = self.unit.globals_frame if self.unit is not None else None
        actual = frame
        while actual is not None and actual is not globales:
            cell = actual.cells.get(name)
            if cell is not None:
                return cell
            actual = actual.parent
        return None

    def _element_cell(self, base: Any, index: Any, *, ln: int, col: int) -> Cell:
        """Celda del elemento ``base[index]`` (secc. 8.x — memoria contigua).

        Opera sobre un :class:`Block` de ``__reserve__`` (el caso de los
        vectores) o, por comodidad, sobre un puntero a UNA celda (índice 0).
        Como ``&buf[i]``, lectura y escritura por índice comparten destino con
        el resto del sistema de memoria (la celda es la única dueña del estado).
        """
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
        """Celda del campo ``base.field`` con DEREF IMPLÍCITO de punteros
        (``s.text`` con ``s: String ptr`` — secc. 8.2)."""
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
