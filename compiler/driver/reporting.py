"""``Reporter``: lo que el pipeline dice hacia fuera mientras compila (``info``, ``warn``...).

La CLI pasa uno que imprime (``info`` a stdout, ``warn`` a stderr); el
defecto, :class:`SilentReporter`, no dice nada. Métricas, artefactos y
tiempos viajan en el resultado, no aquí.
"""

from __future__ import annotations

from typing import List, Protocol


class Reporter(Protocol):
    """Lo que el driver necesita de su llamador."""

    def info(self, message: str) -> None:
        """Un hecho de la compilación (un volcado escrito, un resumen)."""

    def warn(self, message: str) -> None:
        """Algo que salió mal sin ser un diagnóstico con posición: una nota,
        una dependencia que falta, una unidad que no se pudo emitir."""

    def diagnostics(self, title: str, errors: List) -> None:
        """Un grupo de diagnósticos de una fase, ya acumulados."""


class SilentReporter:
    """No dice nada; es el reporter por defecto."""

    def info(self, message: str) -> None:
        pass

    def warn(self, message: str) -> None:
        pass

    def diagnostics(self, title: str, errors: List) -> None:
        pass


__all__ = ["Reporter", "SilentReporter"]
