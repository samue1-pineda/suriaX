"""Rutas de fuente: comparar dos rutas y saber de qué fuente viene una declaración."""

from __future__ import annotations

import os


def misma_ruta(ruta: str) -> str:
    """Una ruta en la forma en que se comparan: absoluta, con las barras del
    sistema y, donde el sistema no distingue mayúsculas, en minúsculas. El
    editor y el compilador escriben la misma ruta de formas distintas."""
    return os.path.normcase(os.path.abspath(ruta))
