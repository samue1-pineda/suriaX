"""Las dos raíces: SuriaXRuntimeError (RTxxx, no se atrapa) y ExcepcionDelPrograma (EXCxxx, la atrapa un try)."""

from __future__ import annotations

from typing import Optional


class SuriaXRuntimeError(Exception):
    """Base de todos los errores de ejecución del intérprete.

    ``severity`` (ver ``compiler/suriax_errors/error.Severity``): un error de runtime
    corta la ejecución, así que por defecto es ``"critical"``; las violaciones
    de MEMORIA lo suben a ``"panic"`` (la clase más grave — es el error que el
    backend de memoria hace cumplir)."""

    code = "RT000"
    severity = "critical"

    def __init__(self, message: str, *, ln: int = 0, col: int = 0,
                 fn: Optional[str] = None, file: Optional[str] = None):
        self.message = message
        self.ln = ln
        self.col = col
        self.fn = fn
        #: archivo de la posición cuando NO es el programa principal (una
        #: librería). Lo pone el evaluador con :meth:`set_file`.
        self.file = file
        #: la unidad donde ocurrió (``loader.Unit``), una vez situado; ``None``
        #: mientras no se sepa. Lo usa el evaluador para no situarlo dos veces.
        self.unit = None
        super().__init__(self._texto())

    def _texto(self) -> str:
        # Con archivo, la posición sale como en los diagnósticos de una
        # librería al compilar: '(ruta:linea:col)'. Sin él (el programa
        # principal) sigue siendo '(linea:col)': el usuario sabe qué archivo
        # ejecutó, y lo que confundía era una línea de OTRO archivo.
        if self.fn:
            where = f" ({self.fn}:"
        elif self.file:
            where = f" ({self.file}:"
        else:
            where = " ("
        loc = f"{where}{self.ln}:{self.col})" if self.ln else ""
        return f"{self.code}: {self.message}{loc}"

    def set_file(self, unit, file: Optional[str]) -> "SuriaXRuntimeError":
        """Dice en qué unidad (y, si no es el programa, en qué archivo) está la
        posición del error, y rehace el texto. Solo la primera vez: quien
        sitúa primero es la sentencia más interna, la que falló."""
        if self.unit is None:
            self.unit = unit
            self.file = file
            self.args = (self._texto(),)
        return self

    def ubicar(self, ln: int, col: int) -> "SuriaXRuntimeError":
        """Pone la posición si el error no traía una y devuelve el mismo error.

        Un intrínseco del host no sabe desde dónde lo llamaron: su error nace
        sin posición y la pone quien hizo la llamada. Asignar ``ln`` a mano no
        bastaba: el texto del error ya estaba armado sin ella."""
        if not self.ln:
            self.ln, self.col = ln, col
            self.args = (self._texto(),)
        return self


class ExcepcionDelPrograma(SuriaXRuntimeError):
    """Base de los errores de ejecución que el programa PUEDE ATRAPAR.

    El ``try`` del intérprete la recibe igual que un ``throw``: la convierte
    en un valor del struct ``excepciones.<tipo_excepcion>`` (declarado en
    ``stdlib/excepciones.libsrx``) con el mensaje y la posición, y la pasa por
    las mismas ramas ``catch``. Por eso la conversión vive en UN sitio (el
    ``try``) y no en cada ``raise``: quien detecta el fallo no necesita saber
    si alguien lo va a atrapar.
    """
    tipo_excepcion = ""
