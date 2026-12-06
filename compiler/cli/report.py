"""Cómo se ve el compilador en una terminal: los hechos a stdout y los diagnósticos a stderr."""

from __future__ import annotations

import sys
import time
from typing import List

from compiler.driver import CompileResult


class TerminalReporter:
    """El :class:`~driver.reporting.Reporter` de la línea de comandos."""

    def info(self, message: str) -> None:
        print(message)

    def warn(self, message: str) -> None:
        print(message, file=sys.stderr)

    def diagnostics(self, title: str, errors: List) -> None:
        print(f"\n=== {title} ({len(errors)}) ===", file=sys.stderr)
        for err in errors:
            sev = getattr(err, "severity", "critical")
            print(f"  [{sev}] {err.code}: {err.message}  ({err.loc})",
                  file=sys.stderr)


def print_result(result: CompileResult) -> None:
    """Lo que se imprime al terminar de compilar: log, tiempos y reporte."""
    if result.log_file:
        print(f"(diagnosticos registrados en {result.log_file})",
              file=sys.stderr)


def print_times(result: CompileResult) -> None:
    """Tiempos por fase (``--time``), incluida la ejecución si la hubo.

    El TOTAL es el reloj de pared del proceso; lo que no cae en ninguna fase
    (arranque de Python, importación del compilador) sale como ``arranque``.
    """
    filas = list(result.times.items())
    fases = sum(secs for _n, secs in filas)
    reloj = _reloj_de_pared()
    if reloj is not None and reloj > fases:
        filas.insert(0, ("arranque", reloj - fases))
    total = reloj if reloj is not None else fases
    print("\n=== tiempos por fase ===", file=sys.stderr)
    for name, secs in filas:
        print(f"  {name:<14} {secs * 1000:8.2f} ms", file=sys.stderr)
    print(f"  {'TOTAL':<14} {total * 1000:8.2f} ms", file=sys.stderr)


def _reloj_de_pared():
    """Segundos desde que arrancó el proceso (``ARRANQUE`` de
    ``compiler/main.py``), o ``None`` si el compilador se usa como librería.
    Se consulta por ``sys.modules`` para no importar ``main``."""
    inicio = getattr(sys.modules.get("__main__"), "ARRANQUE", None)
    if inicio is None:
        return None
    return time.perf_counter() - inicio


def print_file_not_found(path: str) -> None:
    print(f"archivo no encontrado: {path}", file=sys.stderr)


__all__ = ["TerminalReporter", "print_result", "print_times",
           "print_file_not_found"]
