"""Bloques de mem: reservar, copiar, sacar, mover, soltar; bits de un float."""

from __future__ import annotations

import struct
from typing import Any
from ..errors import IndexOutOfRangeError, NotIndexableError
from ..memory.block import Block
from ..values import copy_on_bind


def _suriax_reserve(size: Any) -> Block:
    """``__reserve__(int n)`` -> bloque de ``n`` celdas contiguas (``null``)."""
    if not isinstance(size, int) or isinstance(size, bool) or size < 0:
        raise IndexOutOfRangeError(
            f"__reserve__ requiere un tamaño entero >= 0 (recibió {size!r})")
    return Block(size)


def _suriax_copy(dst: Any, src: Any, n: Any) -> None:
    """``__copy__(dst, src, n)`` -> copia por valor ``n`` elementos de ``src`` a ``dst``, con límites."""
    if not isinstance(dst, Block) or not isinstance(src, Block):
        raise NotIndexableError(
            "__copy__ opera sobre bloques de __reserve__ (dst y src)")
    if not isinstance(n, int) or isinstance(n, bool) or n < 0:
        raise IndexOutOfRangeError(
            f"__copy__ requiere un conteo entero >= 0 (recibió {n!r})")
    if n > len(src) or n > len(dst):
        raise IndexOutOfRangeError(
            f"__copy__ de {n} elementos excede el tamaño de origen "
            f"({len(src)}) o destino ({len(dst)})")
    # por valor, como en la VM: soltar el viejo destruye lo que tiene
    for i in range(n):
        dst.cells[i].write(copy_on_bind(src.cells[i].read()))


def _suriax_take(block: Any, i: Any) -> Any:
    """``__take__(bloque, i)`` -> saca el valor de la celda ``i``, que queda movida.

    El valor pasa a quien lo recibe; el bloque ya no lo destruye al soltarse.
    """
    if not isinstance(block, Block):
        raise NotIndexableError(
            f"__take__ opera sobre un bloque de __reserve__ (recibió {block!r})")
    return block.element(i).move_out()


def _suriax_move(dst: Any, src: Any, n: Any) -> None:
    """``__move__(dst, src, n)`` -> mueve ``n`` celdas de ``src`` a ``dst``; las de origen quedan movidas."""
    if not isinstance(dst, Block) or not isinstance(src, Block):
        raise NotIndexableError(
            "__move__ opera sobre bloques de __reserve__ (dst y src)")
    if not isinstance(n, int) or isinstance(n, bool) or n < 0:
        raise IndexOutOfRangeError(
            f"__move__ requiere un conteo entero >= 0 (recibió {n!r})")
    if n > len(src) or n > len(dst):
        raise IndexOutOfRangeError(
            f"__move__ de {n} elementos excede el tamaño de origen "
            f"({len(src)}) o destino ({len(dst)})")
    for i in range(n):
        dst.cells[i].write(src.cells[i].move_out())


def _suriax_release(block: Any) -> None:
    """``__release__(bloque)`` -> marca cada celda como liberada; un acceso posterior es RT003.

    No devuelve memoria al sistema: eso lo hace el recolector de Python.
    """
    if not isinstance(block, Block):
        raise NotIndexableError(
            "__release__ opera sobre un bloque de __reserve__ "
            f"(recibió {block!r})")
    for cell in block.cells:
        cell.free()
        # cambia el mensaje de un acceso posterior (ver 'freed_message')
        cell.released = True


def _float_bits(x: float) -> int:
    return struct.unpack("<q", struct.pack("<d", float(x)))[0]


def _float_from_bits(bits: int) -> float:
    return struct.unpack("<d", struct.pack("<q", bits))[0]
