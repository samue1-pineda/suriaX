"""El depurador, hablado en DAP (Debug Adapter Protocol).

DAP es el protocolo con el que un editor habla con un depurador: mensajes
JSON por la entrada y la salida estándar, cada uno precedido de su longitud.
Lo entienden VS Code, Neovim, Emacs, los IDE de JetBrains y otros, así que
hablarlo aquí —y no dentro de una extensión— deja toda la lógica en el
compilador y a cada editor solo el trabajo de lanzar este proceso:

    python compiler/main.py --dap

Este módulo es SOLO la traducción. Cuándo parar y qué hay a la vista lo
decide ``depurador.py``, que no sabe que existe un protocolo.

Dos hilos, cada uno con un trabajo:

 * el principal LEE las peticiones del editor y las contesta;
 * el del programa compila y ejecuta. Cuando el depurador lo detiene, ese
   hilo avisa al editor (``stopped``) y espera; una petición de seguir lo
   despierta.

Lo que el programa escribe no va a la salida estándar —es el canal del
protocolo—: se convierte en eventos ``output``.

La columna de suriaX, la **propiedad**, llega al editor de dos formas: como
el tipo de cada variable (lo que el editor enseña al pasar por encima) y como
un ámbito propio, ``Propiedad``, donde cada nombre dice si sigue siendo
dueño de su valor.
"""

# Este paquete reemplaza al modulo dap.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .channel import _THREAD_ID, _THREAD_NAME, _STEP_KINDS, _Shutdown, _EditorOutput
from .narrator import _Narrator
from .adapter import Adaptador
from .entry import main

__all__ = ["Adaptador", "main"]
