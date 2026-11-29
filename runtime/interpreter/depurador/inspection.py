"""Lo que se puede mirar con el programa detenido: marcos, locales, globales, buscar un nombre."""

from __future__ import annotations

from typing import Dict, List, Optional
from ..memory.pointer import CellState
from .model import Marco, Variable, _is_data, _variable_from_cell


class InspectionMixin:
    __slots__ = ()

    def marcos(self) -> List[Marco]:
        """La pila de llamadas, la más reciente primero."""
        pila = list(reversed(self.pila))
        if not pila and self._modulo is not None:
            pila = [self._modulo]
        return pila

    @staticmethod
    def locales(marco: Marco) -> List[Variable]:
        """Los nombres a la vista en el marco: del bloque actual hacia fuera,
        hasta los parámetros. Un nombre que tapa a otro sale una vez."""
        vistos: Dict[str, Variable] = {}
        frame = marco.frame
        limite = marco.raiz.parent
        while frame is not None and frame is not limite:
            for nombre, celda in frame.cells.items():
                if nombre not in vistos:
                    vistos[nombre] = _variable_from_cell(nombre, celda)
            frame = frame.parent
        return list(vistos.values())

    @staticmethod
    def globales(marco: Marco) -> List[Variable]:
        """Las variables de nivel superior de la unidad del marco. Las
        funciones, los tipos y los módulos importados no son variables."""
        frame = marco.unidad.globals_frame
        if frame is None:
            return []
        return [_variable_from_cell(nombre, celda) for nombre, celda in frame.cells.items()
                if celda.state is not CellState.LIVE or _is_data(celda.value)]

    def busca(self, marco: Marco, nombre: str) -> Optional[Variable]:
        """El valor de un nombre a la vista (para un panel de inspección)."""
        for variable in self.locales(marco) + self.globales(marco):
            if variable.nombre == nombre:
                return variable
        return None
