"""El adaptador DAP: estado y bucle de peticiones (una petición = un método _pide_<comando>)."""

from __future__ import annotations

import threading
from typing import Any, Dict, List, Optional
from .. import depurador as nucleo
from .transport import TransportMixin
from .session import SessionMixin
from .execution import ExecutionMixin
from .breakpoints import BreakpointsMixin
from .inspection import InspectionMixin
from .stepping import SteppingMixin


class Adaptador(TransportMixin, SessionMixin, ExecutionMixin, BreakpointsMixin, InspectionMixin, SteppingMixin):
    """Una sesión de depuración sobre un par de flujos binarios."""
    def __init__(self, entrada, salida, lee_banderas=None) -> None:
        self._entrada = entrada
        self._salida = salida
        # quien arranca el adaptador le da la función que entiende las
        # banderas de 'launch' (la CLI: ``cli.depurar.banderas``). El
        # depurador es del compilador y no conoce a la terminal; sin ella,
        # una sesión no admite banderas.
        self._lee_banderas = lee_banderas
        self._escribe = threading.Lock()
        self._seq = 0
        self._lanzamiento: Dict[str, Any] = {}
        self._puntos: Dict[str, List[int]] = {}
        self._dep: Optional[nucleo.Depurador] = None
        self._seguir = threading.Event()
        self._hilo: Optional[threading.Thread] = None
        self._terminar = False
        self._fin = threading.Event()
        # lo que el editor puede pedir desplegar mientras está detenido:
        # número -> función que da la lista de variables. Se vacía al seguir,
        # como manda el protocolo (una referencia vale solo durante la parada).
        self._refs: Dict[int, Any] = {}
        self._marcos: List[nucleo.Marco] = []
        # por defecto, como el filtro que el editor trae marcado: parar donde
        # el programa va a terminar por un error.
        self._errores: Optional[str] = nucleo.SIN_ATRAPAR
        self._banderas: Dict[str, dict] = {"compilar": {}, "ejecutar": {}}

    # ------------------------------------------------------------------ #
    # el bucle
    # ------------------------------------------------------------------ #
    def atiende(self) -> int:
        """Lee peticiones hasta que el editor se va. Devuelve el código de
        salida del adaptador (no el del programa)."""
        while True:
            peticion = self._read_message()
            if peticion is None:
                break
            if peticion.get("type") != "request":
                continue
            manejador = getattr(self, "_pide_" + peticion["command"], None)
            if manejador is None:
                self._respond(peticion, error=f"petición sin soporte: "
                                               f"{peticion['command']}")
                continue
            try:
                manejador(peticion, peticion.get("arguments") or {})
            except Exception as exc:  # noqa: BLE001 - se le dice al editor
                self._respond(peticion, error=f"{type(exc).__name__}: {exc}")
            if peticion["command"] == "disconnect":
                break
        self._shut_down()
        return 0


# Nombres que archivos anteriores de este paquete usan al ejecutar y que
# no podían importar al cargar sin formar un ciclo: se los da este archivo.
from . import narrator as _narrator_module  # noqa: E402
_narrator_module.Adaptador = Adaptador
