"""Lo que pide el editor: puntos de parada, seguir, paso, pausa, parar en errores."""

from __future__ import annotations

from typing import Optional
from .kinds import SIN_ATRAPAR, TODOS
from .paths import misma_ruta


class ControlMixin:
    __slots__ = ()

    # ------------------------------------------------------------------ #
    # lo que pide quien depura
    # ------------------------------------------------------------------ #
    def pon_puntos(self, ruta: str, lineas) -> None:
        """Sustituye los puntos de parada de un archivo."""
        clave = misma_ruta(ruta)
        if lineas:
            self.puntos[clave] = {int(n) for n in lineas}
        else:
            self.puntos.pop(clave, None)

    def sigue(self) -> None:
        """Hasta el próximo punto de parada."""
        self._paso = None

    def paso(self, clase: str) -> None:
        """Un paso: ``"entrar"`` (a la siguiente sentencia, esté donde esté),
        ``"pasar"`` (a la siguiente de esta función, sin entrar en las que
        llame) o ``"salir"`` (hasta volver a quien llamó)."""
        if clase not in ("entrar", "pasar", "salir"):
            raise ValueError(f"paso desconocido: {clase}")
        self._paso = clase
        self._hondo = len(self.pila)
        actual = self.detenido_en
        self._linea = ((self.ruta_de(actual.unidad), actual.linea)
                       if actual is not None else (None, 0))

    def pausa(self) -> None:
        """Parar en la siguiente sentencia. Se puede pedir desde otro hilo."""
        self._pausa = True

    def para_en_errores(self, cuales: Optional[str]) -> None:
        """``SIN_ATRAPAR``: detenerse cuando el programa va a terminar por un
        error. ``TODOS``: en cuanto se lanza cualquiera. ``None``: nunca."""
        if cuales not in (None, SIN_ATRAPAR, TODOS):
            raise ValueError(f"filtro de errores desconocido: {cuales}")
        self.errores = cuales
