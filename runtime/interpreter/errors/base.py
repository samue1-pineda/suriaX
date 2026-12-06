"""Las dos raíces: SuriaXRuntimeError (RTxxx, no se atrapa) y ExcepcionDelPrograma (EXCxxx, la atrapa un try)."""

from __future__ import annotations

from typing import Optional


class SuriaXRuntimeError(Exception):
    """Base de todos los errores de ejecución del intérprete.

    ``severity`` es ``"critical"``; las violaciones de memoria la suben a ``"panic"``.
    """

    code = "RT000"
    severity = "critical"

    def __init__(self, message: str, *, ln: int = 0, col: int = 0,
                 fn: Optional[str] = None, file: Optional[str] = None):
        self.message = message
        self.ln = ln
        self.col = col
        self.fn = fn
        #: archivo de la posición cuando no es el programa principal (ver :meth:`set_file`)
        self.file = file
        #: la unidad donde ocurrió (``loader.Unit``); ``None`` mientras no se sepa
        self.unit = None
        super().__init__(self._texto())

    def _texto(self) -> str:
        # '(ruta:línea:col)' solo fuera del programa principal, como los
        # diagnósticos de una librería al compilar
        if self.fn:
            where = f" ({self.fn}:"
        elif self.file:
            where = f" ({self.file}:"
        else:
            where = " ("
        loc = f"{where}{self.ln}:{self.col})" if self.ln else ""
        return f"{self.code}: {self.message}{loc}"

    def set_file(self, unit, file: Optional[str]) -> "SuriaXRuntimeError":
        """Dice en qué unidad (y archivo, si no es el programa) está la posición, y rehace el texto.

        Solo la primera vez: quien sitúa primero es la sentencia más interna.
        """
        if self.unit is None:
            self.unit = unit
            self.file = file
            self.args = (self._texto(),)
        return self

    def ubicar(self, ln: int, col: int) -> "SuriaXRuntimeError":
        """Pone la posición si el error no traía una (un intrínseco no sabe desde dónde lo llamaron)."""
        if not self.ln:
            self.ln, self.col = ln, col
            self.args = (self._texto(),)
        return self


class ExcepcionDelPrograma(SuriaXRuntimeError):
    """Base de los errores de ejecución que el programa puede atrapar.

    El ``try`` la convierte en un valor de ``excepciones.<tipo_excepcion>``
    (``stdlib/excepciones.libsrx``) y la pasa por sus ramas ``catch``.
    """
    tipo_excepcion = ""
