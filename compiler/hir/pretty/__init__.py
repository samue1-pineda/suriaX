"""Vista legible del HIR (``--hir-pretty``): el programa tal como lo dejó el HIR.

Una línea por sentencia, las expresiones con su tipo resuelto y la posición
del fuente a la derecha; también muestra lo que inserta el compilador
(``drop``, ``⟨transfiere⟩``, temporales). Escribe en streaming. Ver
``docs/source/internals/hir.md``.
"""

from __future__ import annotations

from .types import _POS_COL, format_type, _wrapped
from .printer import _Printer
from .api import write_pretty, pretty

__all__ = ["format_type", "pretty", "write_pretty"]
