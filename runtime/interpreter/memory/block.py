"""Bloque de memoria: N celdas contiguas, lo que entrega ``__reserve__`` y recorre ``buf[i]``."""

from __future__ import annotations

from typing import Any

from ..errors import IndexOutOfRangeError, MemoryLimitError
from .pointer import Cell


class Block:
    """Tramo de ``size`` celdas contiguas, todas LIVE con valor ``null``."""

    __slots__ = ("cells",)

    def __init__(self, size: int) -> None:
        # una sola petición de memoria primero: una reserva imposible falla en
        # el acto en vez de crear celdas una a una durante minutos
        try:
            celdas = [None] * size
        except (MemoryError, OverflowError):
            raise MemoryLimitError(
                f"no hay memoria para reservar {size} celdas") from None
        for i in range(size):
            celdas[i] = Cell(None, name=f"[{i}]")
        self.cells = celdas

    def __len__(self) -> int:
        return len(self.cells)

    def element(self, index: int, *, ln: int = 0, col: int = 0) -> Cell:
        """Celda del elemento ``index`` (verificando los límites: RT013)."""
        if not isinstance(index, int) or isinstance(index, bool) \
                or index < 0 or index >= len(self.cells):
            raise IndexOutOfRangeError(
                f"índice {index!r} fuera de rango [0, {len(self.cells)})",
                ln=ln, col=col,
            )
        return self.cells[index]

    def __repr__(self) -> str:
        return f"<block[{len(self.cells)}]>"


__all__ = ["Block"]
