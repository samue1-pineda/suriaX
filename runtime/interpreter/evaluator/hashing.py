"""El hash nativo (splitmix64 y FNV-1a)."""

from __future__ import annotations

from .formatting import _signed


_M64 = (1 << 64) - 1


def _splitmix64(x: int) -> int:
    """El finalizador de splitmix64: mezcla los 64 bits de un entero."""
    z = (x + 0x9E3779B97F4A7C15) & _M64
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & _M64
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & _M64
    return _signed(z ^ (z >> 31))


def _fnv1a(datos: bytes) -> int:
    """FNV-1a de 64 bits."""
    h = 0xCBF29CE484222325
    for b in datos:
        h = ((h ^ b) * 0x100000001B3) & _M64
    return _signed(h)


# Nombres que archivos anteriores de este paquete usan al ejecutar y que
# no podían importar al cargar sin formar un ciclo: se los da este archivo.
from . import formatting as _formatting_module  # noqa: E402
_formatting_module._M64 = _M64
