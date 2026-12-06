"""El compilador como librería: compilar sin terminal, sin ``argparse`` y sin ``stdout``.

    from compiler.driver import CompileOptions, compile_source, execute

    resultado = compile_source("programa.srcx", CompileOptions(run=True))
    if resultado.should_run:
        execute(resultado)

La CLI (``compiler.cli``) es un consumidor más de esta API. Diseño en
``docs/source/internals/driver.md``.
"""

from __future__ import annotations

import sys

#: Margen de recursión para las pasadas sobre un árbol de hasta
#: ``MAX_NESTING`` niveles (el 1000 de Python no alcanza). Va aquí y no en la
#: CLI para que lo tenga todo el que use el compilador como librería.
RECURSION_LIMIT = 10_000
if sys.getrecursionlimit() < RECURSION_LIMIT:
    sys.setrecursionlimit(RECURSION_LIMIT)

from .execute import execute, finish_report  # noqa: E402
from .options import (EXIT_COMPILE_ERROR, EXIT_CONFIG_ERROR,
                      EXIT_EXTENSION_ERROR, EXIT_FILE_NOT_FOUND,
                      EXIT_INTERNAL_ERROR, EXIT_MISSING_DEPENDENCY, EXIT_OK,
                      CompileOptions, CompileResult)
from .pipeline import compile_source, emit_library_units, load_config
from .reporting import Reporter, SilentReporter

__all__ = [
    "CompileOptions", "CompileResult", "Reporter", "SilentReporter",
    "compile_source", "emit_library_units", "execute", "finish_report",
    "load_config",
    "EXIT_OK", "EXIT_COMPILE_ERROR", "EXIT_FILE_NOT_FOUND",
    "EXIT_MISSING_DEPENDENCY", "EXIT_EXTENSION_ERROR", "EXIT_CONFIG_ERROR",
    "EXIT_INTERNAL_ERROR",
]
