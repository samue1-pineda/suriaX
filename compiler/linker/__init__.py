"""**linker_p** — linker de las librerías nativas ``.libsrx`` de suriaX.

Distinto del linker de objetos del backend y del de ``#extern cpp{}`` (ver
``readme.md``): esto resuelve ``#import``/``#from`` entre unidades del
LENGUAJE, liga sus símbolos y detecta ciclos.

Formas soportadas::

    #import IO;                       -- paquete/archivo cuyo alias es 'IO'
    #import IO.print;                 -- submódulo 'print' del paquete 'IO'
    #from IO.print #import __print__; -- un solo símbolo (cero polución)
    #import util;                     -- util.srcx también vale, con NOTA

Reparto de responsabilidades (un módulo por etapa; ninguno importa al
siguiente hacia atrás):

    resolver.py   nombre -> ruta en disco (search paths, padre de paquete)
    loader.py     ruta -> AST -> símbolos, y contrato '#export'
    packages.py   carpeta-paquete: padre + submódulos por alias
    cache.py      caché por ruta absoluta + guard de imports circulares
    library.py    la estructura 'LoadedLibrary' que produce todo lo anterior

**Regla central**: un módulo se llama como su ALIAS (``#export``), no como
su archivo ni como su carpeta.

Este paquete NO importa ``config/``: ``compiler/main.py`` pasa la configuración ya
cargada (``libraries.libsrx_paths``).

**SUBSISTEMA REUSABLE — corte para V1 (deuda anotada, no movida).** La
resolución de librerías es lógica del ECOSISTEMA, no del frontend de V0: V1
(el compilador escrito en suriaX/libsrx) necesitará el MISMO contrato de
``#import``/``#export``/paquetes. Por eso este paquete ya está desacoplado a
propósito — su ÚNICO acoplamiento a V0 es ``error_handler`` (para construir
los ``SemanticError``); todo lo demás (rutas, config) entra por parámetro. Se
mantiene físicamente en ``compiler/src/`` por ahora (evitar churn y el choque de
nombre: ``import src`` resuelve a ``compiler/src``, y la raíz ``src/`` está
reservada para el código suriaX de V1 — ver ``selfhost/readme.md``). Cuando se
levante V1, este es un candidato claro a extraerse a un paquete top-level
compartido (``linker_p/`` junto a ``runtime/`` y ``config/``): la única
costura a cambiar es de dónde vienen los tipos de error.
"""


# La lógica vive en 'loading.py'; este archivo solo publica el paquete.
from __future__ import annotations

from .cache import clear_cache, nueva_compilacion
from .library import LoadedLibrary
from .loader import NOTE_SRCX_AS_LIB
from .loading import load_library
from .resolver import find_library, search_paths

__all__ = [
    "LoadedLibrary", "load_library", "clear_cache", "nueva_compilacion", "search_paths",
    "find_library", "NOTE_SRCX_AS_LIB",
]

