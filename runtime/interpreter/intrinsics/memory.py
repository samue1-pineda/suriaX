"""Bloques de mem: reservar, copiar, sacar, mover, soltar; bits de un float."""

from __future__ import annotations

import struct
from typing import Any
from ..errors import IndexOutOfRangeError, NotIndexableError
from ..memory.block import Block
from ..values import copy_on_bind


def _suriax_reserve(size: Any) -> Block:
    """``__reserve__(int n)`` -> bloque de ``n`` celdas contiguas (``null``).

    Es la reserva CRUDA que una librería de vector (``stdlib/mem``) usa como
    almacén; la indexación ``buf[i]`` del evaluator recorre estas celdas.
    """
    if not isinstance(size, int) or isinstance(size, bool) or size < 0:
        raise IndexOutOfRangeError(
            f"__reserve__ requiere un tamaño entero >= 0 (recibió {size!r})")
    return Block(size)


def _suriax_copy(dst: Any, src: Any, n: Any) -> None:
    """``__copy__(dst, src, n)`` -> copia ``n`` elementos de ``src`` a ``dst``.

    Ambos son bloques de ``__reserve__``; copia por VALOR celda a celda (lo
    que necesita el crecimiento de un vector: reservar mayor, copiar, liberar
    el viejo). Verifica límites en ambos extremos.
    """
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
    # POR VALOR: un struct se copia (con sus bloques), como en la VM. Antes
    # los dos bloques compartian el mismo objeto, y soltar el viejo —que
    # destruye lo que tiene— se llevaba los datos del nuevo.
    for i in range(n):
        dst.cells[i].write(copy_on_bind(src.cells[i].read()))


def _suriax_take(block: Any, i: Any) -> Any:
    """``__take__(bloque, i)`` -> SACA el valor de la celda ``i``.

    La celda queda MOVIDA (vacía): el valor tiene un dueño nuevo —quien lo
    recibe— y el bloque ya no lo destruye al soltarse. Leerla otra vez es
    RT001; escribirla la revive. Es lo que necesita ``pop`` de un vector de
    valores con destructor: devolver una COPIA dejaría dos dueños.
    """
    if not isinstance(block, Block):
        raise NotIndexableError(
            f"__take__ opera sobre un bloque de __reserve__ (recibió {block!r})")
    return block.element(i).move_out()


def _suriax_move(dst: Any, src: Any, n: Any) -> None:
    """``__move__(dst, src, n)`` -> MUEVE ``n`` celdas de ``src`` a ``dst``.

    Como ``__copy__``, pero las celdas de origen quedan vacías: cada valor
    tiene un solo dueño, ahora el bloque nuevo. Es como crece un vector de
    valores con destructor: reservar mayor, mover y soltar el viejo (que ya
    no tiene nada que destruir).
    """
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
    """``__release__(bloque)`` -> el bloque deja de ser válido.

    No devuelve memoria al sistema —de eso se encarga el recolector de
    Python, y en el backend nativo lo hará el asignador de verdad—: lo que
    hace es marcar cada celda como LIBERADA, que es el invariante que le
    importa al lenguaje. Así un acceso posterior falla con el
    ``UseAfterFreeError`` que ya existe, en vez de leer un bloque que su
    dueño creía haber soltado.

    Es lo que permite que un contenedor CREZCA sin fugar: reservar mayor,
    copiar y soltar el viejo (ver ``stdlib/mem/main.libsrx``).
    """
    if not isinstance(block, Block):
        raise NotIndexableError(
            "__release__ opera sobre un bloque de __reserve__ "
            f"(recibió {block!r})")
    for cell in block.cells:
        cell.free()
        # quien la lea despues por un prestamo viejo sabra que fue el BLOQUE
        # el que se solto (el contenedor crecio o murio), no un 'free' suyo
        cell.released = True


def _float_bits(x: float) -> int:
    return struct.unpack("<q", struct.pack("<d", float(x)))[0]


def _float_from_bits(bits: int) -> float:
    return struct.unpack("<d", struct.pack("<q", bits))[0]
