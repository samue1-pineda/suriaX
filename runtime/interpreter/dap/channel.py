"""El canal con el editor: el fin pedido y la salida del programa hacia la consola del editor."""

from __future__ import annotations
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .adapter import Adaptador



#: un solo hilo de ejecución: suriaX no tiene concurrencia.
_THREAD_ID = 1


_THREAD_NAME = "principal"


_STEP_KINDS = {"next": "pasar", "stepIn": "entrar", "stepOut": "salir"}


class _Shutdown(BaseException):
    """Corta el programa desde dentro cuando el editor se desconecta. No es
    una ``Exception`` a propósito: ningún ``except Exception`` del intérprete
    debe poder tragársela."""


class _EditorOutput:
    """Lo que el programa escribe, convertido en eventos ``output``."""

    def __init__(self, adaptador: "Adaptador", categoria: str) -> None:
        self._adaptador = adaptador
        self._categoria = categoria

    def write(self, texto: str) -> int:
        if texto:
            self._adaptador.evento("output", {"category": self._categoria,
                                              "output": texto})
        return len(texto)

    def flush(self) -> None:
        pass

    def isatty(self) -> bool:
        return False
