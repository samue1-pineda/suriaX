"""Arrancar el adaptador sobre stdin/stdout."""

from __future__ import annotations

import sys
from .adapter import Adaptador


def main(lee_banderas=None) -> int:
    """El adaptador sobre la entrada y la salida estándar del proceso.

    ``lee_banderas(programa, escritas) -> {"compilar": {...}, "ejecutar":
    {...}}`` traduce el ``flags`` de ``launch``; lanza ``ValueError`` con un
    mensaje para quien lo escribió."""
    return Adaptador(sys.stdin.buffer, sys.stdout.buffer,
                     lee_banderas=lee_banderas).atiende()
