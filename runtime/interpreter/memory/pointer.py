"""Celdas y punteros: las instrucciones de memoria del runtime.

Estados de una celda: ``LIVE``; ``MOVED`` (leerla es RT001, moverla otra vez
RT002); ``FREED`` (cualquier acceso es RT003).
"""

from __future__ import annotations

from enum import Enum, auto
from typing import Any, Optional

from ..errors import (
    DoubleMoveError, UseAfterFreeError, UseAfterMoveError,
)


class CellState(Enum):
    LIVE = auto()
    MOVED = auto()
    FREED = auto()


class PyCell:
    """Una ubicación de memoria con nombre (variable, parámetro o campo), en Python puro.

    Es la alternativa portátil a :class:`~.native.NativeCell`, con la misma interfaz.
    """

    __slots__ = ("value", "state", "name", "released")

    def __init__(self, value: Any = None, *, name: str = "?") -> None:
        self.value = value
        self.state = CellState.LIVE
        self.name = name
        #: la liberó '__release__' al soltar su bloque, no un 'free' del
        #: programa (cambia el mensaje, ver 'freed_message')
        self.released = False

    def read(self, *, ln: int = 0, col: int = 0) -> Any:
        if self.state is CellState.MOVED:
            raise UseAfterMoveError(
                f"'{self.name}' se usa después de 'move' (detectado en runtime)",
                ln=ln, col=col,
            )
        if self.state is CellState.FREED:
            raise UseAfterFreeError(
                freed_message(self, "se usa"), ln=ln, col=col,
            )
        return self.value

    def write(self, value: Any, *, ln: int = 0, col: int = 0) -> None:
        if self.state is CellState.FREED:
            raise UseAfterFreeError(
                freed_message(self, "se escribe"), ln=ln, col=col,
            )
        # escribir revive una celda movida, como la reasignación en memory_check
        self.value = value
        self.state = CellState.LIVE

    def move_out(self, *, ln: int = 0, col: int = 0) -> Any:
        """``move x``: transfiere el valor e INVALIDA la celda."""
        if self.state is CellState.MOVED:
            raise DoubleMoveError(
                f"'{self.name}' ya fue movido", ln=ln, col=col,
            )
        if self.state is CellState.FREED:
            raise UseAfterFreeError(
                f"'move' sobre '{self.name}' ya liberado", ln=ln, col=col,
            )
        value = self.value
        self.value = None
        self.state = CellState.MOVED
        return value

    def free(self, *, ln: int = 0, col: int = 0) -> None:
        """``free``: marca la celda como liberada (todo acceso posterior —
        directo o a través de un puntero — es RT003)."""
        if self.state is CellState.FREED:
            raise UseAfterFreeError(
                f"doble 'free' sobre '{self.name}'", ln=ln, col=col,
            )
        self.value = None
        self.state = CellState.FREED


class Pointer:
    """Valor puntero: una :class:`Cell` y su permiso de escritura.

    ``mut`` refleja el tipo estático y solo se usa en trazas: la Semántica ya
    impidió las escrituras ilegales (SEM015).
    """

    __slots__ = ("cell", "mut", "target")

    def __init__(self, cell: Cell, *, mut: bool, target: Any = None) -> None:
        self.cell = cell
        self.mut = mut
        #: el objeto prestado en el préstamo de un elemento de un bloque
        #: (``&b[i]``); ``None`` en el de una variable o un campo
        self.target = target

    def deref(self, *, ln: int = 0, col: int = 0) -> Any:
        """El valor apuntado, comprobando que el préstamo siga vivo.

        El préstamo de un elemento presta el objeto, no la celda: si el
        contenedor lo reemplazó o lo sacó es RT003, como en la VM. El de una
        variable sigue a la celda: ``p = &x; x = 5`` lee 5.
        """
        value = self.cell.read(ln=ln, col=col)
        if self.target is not None and value is not self.target:
            raise UseAfterFreeError(
                f"el elemento prestado ('{self.cell.name}') ya no existe: el "
                "contenedor lo reemplazó o lo sacó (por ejemplo con 'set', "
                "'take' o 'pop'), y el préstamo murió con él. Pide el "
                "préstamo justo antes de usarlo",
                ln=ln, col=col)
        return value

    def __repr__(self) -> str:
        flag = " mutable" if self.mut else ""
        return f"<ptr{flag} -> {self.cell.name} ({self.cell.state.name.lower()})>"


def freed_message(cell: Any, action: str) -> str:
    """El mensaje de un acceso a una celda liberada.

    Si la soltó ``__release__`` con su bloque, la causa es que el contenedor
    reubicó su almacenamiento o murió, no un ``free`` del programa.
    """
    if getattr(cell, "released", False):
        return (f"'{cell.name}' {action} después de que su contenedor "
                "reubicara su almacenamiento (creció y movió los elementos a "
                "otro bloque) o muriera: un préstamo de un elemento ('at', "
                "'at_mut', 'data') no sobrevive a eso")
    return f"'{cell.name}' {action} después de 'free'"


def _select_cell():
    """El backend de memoria: nativo (``memory_c``) si carga, si no Python puro.

    ``SURIAX_NATIVE_MEM=0`` fuerza Python; ``=1`` exige el nativo.
    """
    import os
    pref = os.environ.get("SURIAX_NATIVE_MEM")
    if pref == "0":
        return PyCell
    from . import native  # import diferido: rompe el ciclo con este modulo
    if pref == "1" and not native.AVAILABLE:
        raise RuntimeError(
            "SURIAX_NATIVE_MEM=1 pero el backend nativo 'memory_c' no cargó "
            f"({native.LOAD_ERROR}). Compílalo con el intérprete actual: "
            "cmake -S . -B build && cmake --build build --target suriax-native"
        )
    return native.NativeCell if native.AVAILABLE else PyCell


#: la celda que usa el intérprete (nativa o Python, ver _select_cell)
Cell = _select_cell()


__all__ = ["Cell", "PyCell", "CellState", "Pointer", "freed_message"]
