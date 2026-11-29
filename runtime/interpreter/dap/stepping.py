"""Reanudar, pasos y pausa."""

from __future__ import annotations

from typing import Optional
from .channel import _STEP_KINDS


class SteppingMixin:
    __slots__ = ()

    # ------------------------------------------------------------------ #
    # seguir
    # ------------------------------------------------------------------ #
    def _resume(self, peticion, cuerpo: Optional[dict] = None) -> None:
        self._respond(peticion, cuerpo)
        self._seguir.set()

    def _pide_continue(self, peticion, args) -> None:
        if self._dep is not None:
            self._dep.sigue()
        self._resume(peticion, {"allThreadsContinued": True})

    def _step(self, peticion, args) -> None:
        if self._dep is not None:
            self._dep.paso(_STEP_KINDS[peticion["command"]])
        self._resume(peticion)

    _pide_next = _pide_stepIn = _pide_stepOut = _step

    def _pide_pause(self, peticion, args) -> None:
        if self._dep is not None:
            self._dep.pausa()
        self._respond(peticion)
