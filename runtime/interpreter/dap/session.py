"""Arranque y fin de la sesión: initialize, launch, configurationDone, terminate, disconnect."""

from __future__ import annotations

import os
import threading
from .. import depurador as nucleo


class SessionMixin:
    __slots__ = ()

    def _shut_down(self) -> None:
        """Suelta al programa si estaba detenido, para que termine."""
        self._terminar = True
        if self._dep is not None:
            self._dep.pausa()
        self._seguir.set()
        if self._hilo is not None:
            self._hilo.join(timeout=5)

    # ------------------------------------------------------------------ #
    # arranque
    # ------------------------------------------------------------------ #
    def _pide_initialize(self, peticion, args) -> None:
        self._respond(peticion, {
            "supportsConfigurationDoneRequest": True,
            "supportsEvaluateForHovers": True,
            "supportsTerminateRequest": True,
            "supportsExceptionInfoRequest": True,
            "exceptionBreakpointFilters": [
                {"filter": nucleo.SIN_ATRAPAR, "default": True,
                 "label": "Errores que nadie atrapa",
                 "description": "Detenerse donde el programa va a terminar: "
                                "un error de ejecución, o un 'throw' sin "
                                "ningún 'catch' que lo espere."},
                {"filter": nucleo.TODOS, "default": False,
                 "label": "Todos los errores y 'throw'",
                 "description": "Detenerse en cuanto se lanza, aunque un "
                                "'catch' lo vaya a recibir."},
            ],
        })
        self.evento("initialized")

    def _pide_launch(self, peticion, args) -> None:
        programa = args.get("program")
        if not programa or not os.path.isfile(programa):
            self._respond(peticion, error=f"no existe el programa: {programa!r}")
            return
        # las banderas se comprueban AHORA: un error de escritura en
        # launch.json se dice al lanzar, no a mitad de la sesión.
        escritas = list(args.get("flags") or [])
        if escritas and self._lee_banderas is None:
            self._respond(peticion, error="este depurador se arrancó sin "
                           "lector de banderas: 'flags' no se admite")
            return
        if escritas:
            self._banderas = self._lee_banderas(programa, escritas)
        self._lanzamiento = args
        self._respond(peticion)

    def _pide_configurationDone(self, peticion, args) -> None:  # noqa: N802
        self._respond(peticion)
        self._hilo = threading.Thread(target=self._run_program, name="programa",
                                      daemon=True)
        self._hilo.start()

    def _pide_terminate(self, peticion, args) -> None:
        self._respond(peticion)
        self._shut_down()

    def _pide_disconnect(self, peticion, args) -> None:
        self._respond(peticion)
