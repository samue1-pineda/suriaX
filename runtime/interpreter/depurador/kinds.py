"""El vocabulario del depurador: por qué se detuvo, cuándo parar en errores, estado de una variable."""

from __future__ import annotations



#: por qué se detuvo el programa (los nombres son los del protocolo DAP, que
#: es quien los popularizó; aquí son solo etiquetas).
ENTRADA = "entry"


PUNTO = "breakpoint"


PASO = "step"


PAUSA = "pause"


ERROR = "exception"


#: cuándo detenerse por un error del programa
SIN_ATRAPAR = "sin-atrapar"     # solo si ningún 'catch' lo va a recibir


TODOS = "todos"                 # en cuanto ocurre, lo atrapen o no


DUENA = "dueña"


PRESTADA = "prestada"


MOVIDA = "movida"


LIBERADA = "liberada"


_MODULE = "<módulo>"
