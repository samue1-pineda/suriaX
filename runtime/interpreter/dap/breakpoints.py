"""Puntos de parada y parada en errores."""

from __future__ import annotations

from .. import depurador as nucleo


class BreakpointsMixin:
    __slots__ = ()

    def _pide_setBreakpoints(self, peticion, args) -> None:  # noqa: N802
        ruta = (args.get("source") or {}).get("path") or ""
        lineas = [int(p["line"]) for p in args.get("breakpoints") or []]
        self._puntos[ruta] = lineas
        if self._dep is not None:
            self._dep.pon_puntos(ruta, lineas)
        self._respond(peticion, {"breakpoints": [
            {"verified": True, "line": n} for n in lineas]})

    def _pide_setExceptionBreakpoints(self, peticion, args) -> None:  # noqa: N802
        filtros = list(args.get("filters") or [])
        self._errores = (nucleo.TODOS if nucleo.TODOS in filtros else
                         nucleo.SIN_ATRAPAR if nucleo.SIN_ATRAPAR in filtros
                         else None)
        if self._dep is not None:
            self._dep.para_en_errores(self._errores)
        self._respond(peticion, {"breakpoints": [{"verified": True}
                                                  for _ in filtros]})

    def _pide_exceptionInfo(self, peticion, args) -> None:  # noqa: N802
        error = self._dep.error if self._dep is not None else None
        if error is None:
            raise ValueError("el programa no está detenido por un error")
        codigo, descripcion = error
        self._respond(peticion, {
            "exceptionId": codigo, "description": descripcion,
            "breakMode": "always" if self._errores == nucleo.TODOS
                         else "unhandled"})
