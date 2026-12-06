"""El único cruce del driver hacia ``compiler.config`` (leer el yaml, escribir volcados).

Los demás módulos del paquete importan ``compilerconfig`` desde aquí;
``test/unit/test_frontera_tooling.py`` vigila la frontera.
"""

from __future__ import annotations

import os
from typing import Optional

from compiler.config import compilerconfig

#: dependencias que toda compilación necesita: ninguna (el HIR usa un
#: codec propio, ver docs/source/internals/hir.md)
PHASE_DEPS: set[str] = set()


def load_config(source_path: Optional[str]) -> dict:
    """La configuración del fuente: busca ``.suriaX_config.yaml`` subiendo
    desde el directorio del ``.srcx``. Nunca ``None``: sin yaml, la
    configuración por defecto."""
    start = os.path.dirname(os.path.abspath(source_path)) if source_path else None
    # sin try: los errores del yaml son diagnósticos CFG ('errors_of'); otra
    # excepción es del compilador y sube como ICE000
    return compilerconfig.reload_config(start_dir=start)


__all__ = ["compilerconfig", "PHASE_DEPS", "load_config"]
