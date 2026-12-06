"""Pasada 3 de la Semántica: verificación ligera, intra-función, de ``move`` y ``free``.

Una sola pasada lineal y conservadora (sin punto fijo): ``SEM004``,
``SEM005``, ``SEM023`` y ``SEM024``. Nunca rechaza un programa válido; puede
dejar pasar lo que la ejecución detecta después.
"""

from __future__ import annotations

from .state import MOVIDO, LIBERADO, _Fin, _Muertos
from .paths import _path, _ancestor_end, _exits, _revive
from .checker import _PropiedadChecker
from .entry import run

__all__ = ["run"]
