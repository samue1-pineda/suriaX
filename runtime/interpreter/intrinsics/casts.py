"""Conversiones de ancho fijo (d_types) que pone el host."""

from __future__ import annotations

import math
import struct
from typing import Any, Callable, Dict
from ..errors import InvalidCastRuntimeError


def _int_cast_of(bits: int) -> Callable[[Any], int]:
    """Conversión a un entero con signo de ``bits`` en complemento a dos (``cast<int8>(300)`` -> 44)."""
    modulo = 1 << bits
    mitad = modulo >> 1

    def convertir(valor: Any) -> int:
        # 'bool' es subclase de 'int' en Python
        if not isinstance(valor, int) or isinstance(valor, bool):
            raise InvalidCastRuntimeError(
                f"conversión a un entero de {bits} bits requiere un 'int' "
                f"(recibió {valor!r})")
        bajos = valor & (modulo - 1)
        return bajos - modulo if bajos >= mitad else bajos

    return convertir


def _float_cast_of(formato: str, bits: int) -> Callable[[Any], float]:
    """Conversión a un flotante IEEE-754 de ``bits`` (``struct`` aplica el redondeo del formato).

    Un desbordamiento da infinito, como dice IEEE-754 (``struct`` lanzaría ``OverflowError``).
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


#: Nombre simple del tipo destino (de ``stdlib/d_types``) -> conversión.
CASTS: Dict[str, Callable[[Any], Any]] = {
    "int8": _int_cast_of(8),
    "int16": _int_cast_of(16),
    "int32": _int_cast_of(32),
    "float16": _float_cast_of("e", 16),
    "float32": _float_cast_of("f", 32),
    "float64": _float_cast_of("d", 64),
}


#: Ancho en bytes de cada tipo de :data:`CASTS`; tiene que coincidir con el
#: ``__sizeof__`` que declara la librería.
ANCHOS: Dict[str, int] = {
    "int8": 1, "int16": 2, "int32": 4,
    "float16": struct.calcsize("e"),
    "float32": struct.calcsize("f"),
    "float64": struct.calcsize("d"),
}


def lookup_cast(destino: str) -> Callable[[Any], Any] | None:
    """Conversión nativa hacia el tipo ``destino``, buscada por su nombre simple (``dt_variables.int8`` -> ``int8``)."""
    return CASTS.get(destino.rsplit(".", 1)[-1])
