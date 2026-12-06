"""El depurador del intérprete, sin protocolo: decide cuándo parar y cuenta lo que hay en ese momento.

Quien lo usa le da una función ``al_parar``; el programa sigue cuando vuelve.
"""



from __future__ import annotations

from .kinds import ENTRADA, PUNTO, PASO, PAUSA, ERROR, SIN_ATRAPAR, TODOS, DUENA, PRESTADA, MOVIDA, LIBERADA, _MODULE
from .paths import misma_ruta
from .model import Marco, Variable, _variable_from_cell, _has_children, hijos, _is_data
from .sources import fuente_de
from .debugger import Depurador

__all__ = ["Depurador", "Marco", "Variable", "hijos", "misma_ruta", "fuente_de", "ENTRADA", "PUNTO", "PASO", "PAUSA", "ERROR", "SIN_ATRAPAR", "TODOS", "DUENA", "PRESTADA", "MOVIDA", "LIBERADA"]
