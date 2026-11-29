"""El depurador: el estado compartido entre el hilo del programa y el del editor."""

from __future__ import annotations

from typing import Callable, Dict, List, Optional
from .kinds import ENTRADA
from .model import Marco
from .control import ControlMixin
from .events import EventsMixin
from .location import LocationMixin
from .inspection import InspectionMixin


class Depurador(ControlMixin, EventsMixin, LocationMixin, InspectionMixin):
    """Decide cuándo parar. Un ``Evaluator`` con un depurador lo consulta en
    cada sentencia y en cada llamada."""
    def __init__(self, al_parar: Callable[["Depurador", str], None], *,
                 parar_al_entrar: bool = False) -> None:
        self.al_parar = al_parar
        #: ruta normalizada -> líneas con punto de parada
        self.puntos: Dict[str, set] = {}
        self.pila: List[Marco] = []
        self._modulo: Optional[Marco] = None
        self._rutas: Dict[int, str] = {}
        # cómo seguir: None = hasta el próximo punto; si no, un paso
        self._paso: Optional[str] = ENTRADA if parar_al_entrar else None
        self._hondo = 0                 # profundidad de la pila al pedir el paso
        self._linea = (None, 0)         # (ruta, línea) donde se pidió
        self._pausa = False
        # la última sentencia vista en cada profundidad: para no parar dos
        # veces en la misma línea al avanzar por ella.
        self._previa: Dict[int, tuple] = {}
        #: el marco donde está detenido AHORA; None mientras el programa corre
        self.detenido_en: Optional[Marco] = None
        #: en qué errores parar: None, SIN_ATRAPAR o TODOS
        self.errores: Optional[str] = None
        #: mientras está detenido POR un error: (código, descripción)
        self.error: Optional[tuple] = None
        # cuántos 'try' con algún 'catch' hay abiertos ahora mismo: si es
        # cero, lo que se lance no lo recibe nadie.
        self._intentos = 0
        self._visto = None              # el error ya avisado, mientras sube
