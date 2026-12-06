"""Lo que el compilador cuenta mientras compila, convertido en eventos de salida."""

from __future__ import annotations

from typing import List


class _Narrator:
    """Lo que el compilador cuenta mientras compila, para la consola del
    editor: los diagnósticos van a ``stderr``, lo demás no hace falta."""

    def __init__(self, adaptador: _adapter.Adaptador) -> None:
        self._adaptador = adaptador

    def _dice(self, texto: str) -> None:
        self._adaptador.evento("output", {"category": "stderr",
                                          "output": texto + "\n"})

    def info(self, message: str) -> None:
        pass

    def warn(self, message: str) -> None:
        self._dice(message)

    def diagnostics(self, title: str, errors: List) -> None:
        self._dice(f"=== {title} ({len(errors)}) ===")
        for error in errors:
            # la misma línea que escribe la CLI: código, mensaje y posición
            severidad = getattr(error, "severity", "critical")
            self._dice(f"  [{severidad}] {error.code}: {error.message}  "
                       f"({error.loc})")


from . import adapter as _adapter  # noqa: E402  (al final: el ciclo se cierra con el módulo ya completo)
