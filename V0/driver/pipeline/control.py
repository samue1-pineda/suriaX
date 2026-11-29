"""El estado de control de una compilación: en qué fase va y cómo se corta."""

from __future__ import annotations

import time
from contextlib import contextmanager


class PhaseTracker:
    """La fase en curso: lo que un error interno necesita para decir DÓNDE
    estaba el compilador cuando falló."""

    __slots__ = ("current",)

    def __init__(self) -> None:
        self.current = "inicio"


class StopCompilation(Exception):
    """Una fase decidió que la compilación termina aquí, con ``status``.

    No es un error del compilador: es la salida temprana de siempre (config
    rota, extensión rota, fuente ilegible...), que antes era un ``return``
    en mitad de una función de 400 líneas. ``flush_log`` dice si para
    entonces ya había un log abierto que escribir.
    """

    def __init__(self, status: int, *, flush_log: bool = False) -> None:
        super().__init__(status)
        self.status = status
        self.flush_log = flush_log


class TimingMixin:
    """Cronometraje por fase: un 'perf_counter' alrededor de cada etapa, o sea
    una resta por fase. Se mide SIEMPRE y viaja en el resultado; quien lo
    muestre (y si lo muestra) es cosa del llamador."""

    __slots__ = ()

    @contextmanager
    def _timed(self, key: str):
        """Mide el bloque y lo anota en ``times[key]``; si el bloque corta
        (con :class:`StopCompilation` o con un error), no se anota nada."""
        start = time.perf_counter()
        yield
        self.times[key] = time.perf_counter() - start
