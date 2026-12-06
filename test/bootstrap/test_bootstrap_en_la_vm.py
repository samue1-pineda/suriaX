"""El frontend escrito en suriaX (``selfhost/frontend/``), corriendo en la VM y
en el intérprete: el mismo volcado y cero objetos vivos al terminar.

Es el diferencial de ``test/backend/test_vm_diferencial_*.py`` aplicado a la
V1, y reutiliza su maquinaria.
"""

from __future__ import annotations

import os
import sys

_BACKEND = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "backend")
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)

from vm_diferencial_support import _comparar, _del_bootstrap  # noqa: E402


def test_bootstrap_lexer_volcado():
    _comparar(_del_bootstrap("volcado.srcx"))


def test_bootstrap_parser_sintaxis():
    _comparar(_del_bootstrap("sintaxis.srcx"))
