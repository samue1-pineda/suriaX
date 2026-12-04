"""Conversiones de ancho fijo (d_types) que pone el host."""

from __future__ import annotations

import math
import struct
from typing import Any, Callable, Dict
from ..errors import InvalidCastRuntimeError


# --------------------------------------------------------------------------- #
# tipos de ancho fijo (stdlib/d_types): conversiones NATIVAS
# --------------------------------------------------------------------------- #
#
# 'int8' y compañía no son primitivos del lenguaje: son tipos nominales que
# publica una librería. Su ANCHO, en cambio, no se puede escribir en suriaX
# —haría falta aritmética de bits sobre un entero que ya es de 64— así que la
# librería declara la conversión como PROTOTIPO y el host pone el cuerpo:
#
#     hook fn __cast__(int n) -> int8;      // dt_variables.libsrx
#
# Es el mismo patrón de '__write__' y '__reserve__', y es lo que hace que el
# tipo sea REAL en vez de una etiqueta con un '__sizeof__' al lado: antes
# 'cast<int8>(300)' no existía y el valor seguía siendo un entero de Python
# sin ancho ninguno.


def _int_cast_of(bits: int) -> Callable[[Any], int]:
    """Conversión a un entero CON SIGNO de ``bits``, truncando como C.

    Complemento a dos: se queda con los bits bajos y reinterpreta el rango
    alto como negativo (``cast<int8>(300)`` -> 44, ``cast<int8>(128)`` ->
    -128). Es lo que hará la VM/JIT sobre el registro real, así que el
    intérprete sigue sirviendo de oráculo para el differential testing en vez
    de divergir del target nativo.
    """
    modulo = 1 << bits
    mitad = modulo >> 1

    def convertir(valor: Any) -> int:
        # 'bool' es subclase de 'int' en Python: se excluye a mano para que
        # 'true' no se cuele como 1 por una conversión que nadie declaró.
        if not isinstance(valor, int) or isinstance(valor, bool):
            raise InvalidCastRuntimeError(
                f"conversión a un entero de {bits} bits requiere un 'int' "
                f"(recibió {valor!r})")
        bajos = valor & (modulo - 1)
        return bajos - modulo if bajos >= mitad else bajos

    return convertir


def _float_cast_of(formato: str, bits: int) -> Callable[[Any], float]:
    """Conversión a un flotante IEEE-754 de ``bits``, redondeando de verdad.

    Se apoya en ``struct`` (stdlib, sin dependencias): empaquetar y
    desempaquetar en el ancho destino aplica exactamente el redondeo del
    formato — 'binary16' ('e'), 'binary32' ('f') y 'binary64' ('d').

    ``struct`` lanza ``OverflowError`` cuando el valor no cabe, pero IEEE-754
    dice que un desbordamiento redondea a infinito; se traduce aquí para no
    inventar una semántica propia.
    """
    def convertir(valor: Any) -> float:
        if isinstance(valor, bool) or not isinstance(valor, (int, float)):
            raise InvalidCastRuntimeError(
                f"conversión a un flotante de {bits} bits requiere un número "
                f"(recibió {valor!r})")
        try:
            return struct.unpack(formato, struct.pack(formato, float(valor)))[0]
        except OverflowError:
            return math.inf if valor > 0 else -math.inf

    return convertir


#: ``nombre del tipo destino -> conversión``. La clave es el nombre NOMINAL
#: con el que la librería declaró el tipo, igual que el resto de los índices
#: del runtime (hooks y dunders se indexan por el nombre del receptor).
CASTS: Dict[str, Callable[[Any], Any]] = {
    "int8": _int_cast_of(8),
    "int16": _int_cast_of(16),
    "int32": _int_cast_of(32),
    "float16": _float_cast_of("e", 16),
    "float32": _float_cast_of("f", 32),
    "float64": _float_cast_of("d", 64),
}


#: Ancho en BYTES de cada tipo de arriba, derivado del propio formato en vez
#: de repetirlo a mano. Es lo que debe coincidir con el '__sizeof__' que
#: declara la librería: si divergen, el tipo miente sobre su tamaño.
ANCHOS: Dict[str, int] = {
    "int8": 1, "int16": 2, "int32": 4,
    "float16": struct.calcsize("e"),
    "float32": struct.calcsize("f"),
    "float64": struct.calcsize("d"),
}


def lookup_cast(destino: str) -> Callable[[Any], Any] | None:
    """Conversión nativa hacia el tipo nominal ``destino``, si el host la trae.

    Se indexa por el nombre SIMPLE del tipo, no por el calificado con su
    unidad (``dt_variables.int8`` -> ``int8``). La identidad calificada es
    del compilador: sirve para que dos tipos homónimos de librerías distintas
    no compartan hooks. El host, en cambio, no aporta "la conversión del
    int8 de esa librería", aporta "la conversión a un entero de 8 bits" —
    una propiedad del ancho, que es lo que el nombre nombra. Atarla a una
    unidad concreta obligaría a cablear aquí el nombre de la librería que
    hoy lo declara.
    """
    return CASTS.get(destino.rsplit(".", 1)[-1])
