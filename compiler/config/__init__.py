"""Configuración, dependencias y salidas del compilador (yaml, logs, volcados, caché).

La API pública es la de ``compilerconfig``; no se importan los submódulos
directamente. Ver ``docs/source/internals/driver.md``.
"""

from .compilerconfig import *  # noqa: F401,F403
from .compilerconfig import _print_report  # noqa: F401  (lo usa la CLI: --check)
