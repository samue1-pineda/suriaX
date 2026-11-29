"""La ruta del fuente que se está ejecutando."""

from __future__ import annotations

from .paths import misma_ruta
from .sources import fuente_de


class LocationMixin:
    __slots__ = ()

    # ------------------------------------------------------------------ #
    # lo que se puede mirar mientras está detenido
    # ------------------------------------------------------------------ #
    def fija_ruta(self, unidad, ruta: str) -> None:
        """Dice cuál es el fuente de una unidad. Quien compiló el programa lo
        sabe con certeza; ``fuente_de`` solo lo deduce."""
        self._rutas[id(unidad)] = misma_ruta(ruta)

    def ruta_de(self, unidad) -> str:
        """El archivo fuente de una unidad, en la forma en que se comparan."""
        clave = id(unidad)
        if clave not in self._rutas:
            self._rutas[clave] = misma_ruta(fuente_de(unidad))
        return self._rutas[clave]
