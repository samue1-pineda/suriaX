"""Lo que avisa el evaluador al ejecutar: entrar/salir de funciones y de try, cada sentencia, cada error."""

from __future__ import annotations

from .kinds import ENTRADA, ERROR, PASO, PAUSA, PUNTO, SIN_ATRAPAR, _MODULE
from .model import Marco


class EventsMixin:
    __slots__ = ()

    # ------------------------------------------------------------------ #
    # lo que avisa el intérprete
    # ------------------------------------------------------------------ #
    def entra(self, unidad, decl, frame) -> None:
        self.pila.append(Marco(unidad, decl.name, frame))

    def sale(self) -> None:
        self._previa.pop(len(self.pila), None)
        self.pila.pop()

    def en_sentencia(self, unidad, stmt, frame) -> None:
        if self.pila:
            marco = self.pila[-1]
        else:
            # sentencias de nivel de módulo: corren antes de 'main', sin
            # llamada que las contenga.
            if self._modulo is None or self._modulo.unidad is not unidad:
                self._modulo = Marco(unidad, _MODULE, frame)
            marco = self._modulo
        marco.frame = frame
        marco.linea, marco.columna = stmt.ln, stmt.col

        hondo = len(self.pila)
        ruta = self.ruta_de(unidad)
        previa = self._previa.get(hondo)
        self._previa[hondo] = (ruta, stmt.ln, stmt.col)
        # ¿es la misma línea, más adelante? Entonces no es "llegar" a ella.
        avanza = (previa is not None and previa[0] == ruta
                  and previa[1] == stmt.ln and stmt.col > previa[2])

        motivo = None
        if self._pausa:
            motivo = PAUSA
        elif self._paso == ENTRADA:
            motivo = ENTRADA
        elif stmt.ln in self.puntos.get(ruta, ()) and not avanza:
            motivo = PUNTO
        elif self._paso is not None and self._should_stop(hondo, ruta, stmt.ln):
            motivo = PASO
        if motivo is None:
            return
        self._pausa = False
        self._paso = None
        self.detenido_en = marco
        self.al_parar(self, motivo)
        self.detenido_en = None

    def entra_try(self) -> None:
        self._intentos += 1

    def sale_try(self) -> None:
        self._intentos -= 1

    def en_error(self, fallo, atrapable: bool, codigo: str, descripcion: str,
                 unidad, stmt, frame) -> None:
        """El programa acaba de fallar en ``stmt``. Se detiene AQUÍ, con la
        pila y las variables intactas: cuando el error llega arriba del todo
        ya no queda nada que mirar.

        ``atrapable``: un ``throw`` o una excepción del programa, que un
        ``catch`` puede recibir. Un error de memoria (uso tras ``move``) no
        lo es: termina el programa siempre.
        """
        if self.errores is None or fallo is self._visto:
            return                      # el mismo error, subiendo por la pila
        self._visto = fallo
        if self.errores == SIN_ATRAPAR and atrapable and self._intentos > 0:
            return                      # hay un 'catch' esperándolo
        marco = self.pila[-1] if self.pila else self._modulo
        if marco is None:
            marco = self._modulo = Marco(unidad, _MODULE, frame)
        marco.frame = frame
        marco.linea, marco.columna = stmt.ln, stmt.col
        self.detenido_en = marco
        self.error = (codigo, descripcion)
        try:
            self.al_parar(self, ERROR)
        finally:
            self.error = None
            self.detenido_en = None

    def _should_stop(self, hondo: int, ruta: str, linea: int) -> bool:
        otra_linea = (ruta, linea) != self._linea
        if self._paso == "entrar":
            return otra_linea or hondo != self._hondo
        if self._paso == "pasar":
            return hondo < self._hondo or (hondo == self._hondo and otra_linea)
        return hondo < self._hondo          # salir
