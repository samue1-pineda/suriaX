"""Lo que el editor pregunta con el programa detenido: hilos, pila, ámbitos, variables, evaluar."""

from __future__ import annotations

import os
from .. import depurador as nucleo
from .channel import _THREAD_ID, _THREAD_NAME


class InspectionMixin:
    __slots__ = ()

    # ------------------------------------------------------------------ #
    # mientras está detenido
    # ------------------------------------------------------------------ #
    def _pide_threads(self, peticion, args) -> None:
        self._respond(peticion, {"threads": [{"id": _THREAD_ID, "name": _THREAD_NAME}]})

    def _pide_stackTrace(self, peticion, args) -> None:  # noqa: N802
        dep = self._dep
        marcos = []
        for i, marco in enumerate(self._marcos):
            ruta = dep.ruta_de(marco.unidad) if dep is not None else ""
            marcos.append({
                "id": i + 1, "name": marco.nombre,
                "source": {"name": os.path.basename(ruta), "path": ruta},
                "line": marco.linea, "column": marco.columna,
            })
        self._respond(peticion, {"stackFrames": marcos, "totalFrames": len(marcos)})

    def _frame_of(self, numero: int) -> nucleo.Marco:
        if not 1 <= numero <= len(self._marcos):
            raise ValueError("ese marco ya no existe: el programa siguió")
        return self._marcos[numero - 1]

    def _reference_for(self, da_variables) -> int:
        numero = len(self._refs) + 1
        self._refs[numero] = da_variables
        return numero

    def _pide_scopes(self, peticion, args) -> None:
        marco = self._frame_of(int(args.get("frameId", 0)))
        dep = self._dep

        def propiedad():
            return [nucleo.Variable(v.nombre, v.propiedad, v.propiedad, None)
                    for v in dep.locales(marco)]

        self._respond(peticion, {"scopes": [
            {"name": "Locales", "presentationHint": "locals", "expensive": False,
             "variablesReference": self._reference_for(lambda: dep.locales(marco))},
            # de quién es cada valor: lo que un depurador genérico no enseña
            {"name": "Propiedad", "expensive": False,
             "variablesReference": self._reference_for(propiedad)},
            {"name": "Globales", "expensive": False,
             "variablesReference": self._reference_for(lambda: dep.globales(marco))},
        ]})

    def _to_dap_variable(self, variable: nucleo.Variable) -> dict:
        contenido = variable.contenido
        return {
            "name": variable.nombre,
            "value": variable.valor,
            "type": variable.propiedad,
            "variablesReference": (self._reference_for(lambda: nucleo.hijos(contenido))
                                   if contenido is not None else 0),
        }

    def _pide_variables(self, peticion, args) -> None:
        da = self._refs.get(int(args.get("variablesReference", 0)))
        if da is None:
            raise ValueError("esa referencia ya no vale: el programa siguió")
        self._respond(peticion, {"variables": [self._to_dap_variable(v) for v in da()]})

    def _pide_evaluate(self, peticion, args) -> None:
        marco = self._frame_of(int(args.get("frameId") or 1))
        nombre = str(args.get("expression", "")).strip()
        variable = self._dep.busca(marco, nombre) if self._dep else None
        if variable is None:
            raise ValueError(f"'{nombre}' no es un nombre a la vista (por ahora "
                             "solo se pueden mirar nombres, no expresiones)")
        self._respond(peticion, {
            "result": f"{variable.valor}  ({variable.propiedad})",
            "type": variable.propiedad,
            "variablesReference": self._to_dap_variable(variable)["variablesReference"]})
