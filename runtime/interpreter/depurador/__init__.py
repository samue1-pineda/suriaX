"""El depurador del intérprete: parar, mirar y seguir.

Este módulo NO sabe de protocolos ni de editores. Es el núcleo: decide cuándo
se detiene el programa y sabe contar lo que hay en ese momento. Quien lo usa
(``dap/`` para un editor, una prueba, mañana una consola) le da una función
``al_parar`` y él la llama cada vez que el programa se detiene; el programa
sigue cuando esa función vuelve.

Por qué sobre el intérprete: todas las sentencias pasan por un único punto
(``Evaluator.exec_stmt``) que ya tiene la posición en el fuente y el marco con
las variables. El depurador se engancha ahí y en ``call_function``; con el
depurador apagado, el coste es una comparación por sentencia.

Lo que lo hace de suriaX es la columna de **propiedad**. Cada variable vive en
una celda que ya lleva su estado —es la misma que hace cumplir el
use-after-move y el use-after-free—, así que el depurador puede decir, de cada
nombre, si el valor sigue siendo suyo:

    dueña     la variable posee su valor
    prestada  es un puntero: mira (o muta) el valor de otra
    movida    cedió su valor con 'move'; usarla es un error
    liberada  se liberó con 'free'; usarla es un error
"""

# Este paquete reemplaza al modulo depurador.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .kinds import ENTRADA, PUNTO, PASO, PAUSA, ERROR, SIN_ATRAPAR, TODOS, DUENA, PRESTADA, MOVIDA, LIBERADA, _MODULE
from .paths import misma_ruta
from .model import Marco, Variable, _variable_from_cell, _has_children, hijos, _is_data
from .sources import fuente_de
from .debugger import Depurador

__all__ = ["Depurador", "Marco", "Variable", "hijos", "misma_ruta", "fuente_de", "ENTRADA", "PUNTO", "PASO", "PAUSA", "ERROR", "SIN_ATRAPAR", "TODOS", "DUENA", "PRESTADA", "MOVIDA", "LIBERADA"]
