"""Rutas y variables de entorno (como os.path)."""

from __future__ import annotations

import os
from typing import Any, Callable, Dict


# --- stdlib/sistema/rutas: 'os.path' tal cual --------------------------------- #
# Son las MISMAS funciones que usa el compilador (V0) para ubicar librerías y
# escribir sus rutas en el .phir: la V1, que compila en suriaX, tiene que
# producir exactamente las mismas cadenas. La VM las reimplementa en C++ con
# los algoritmos de 'ntpath'/'posixpath' y la prueba diferencial las compara.

def _env_var(nombre: Any) -> str:
    return os.environ.get(str(nombre), "")


RUTAS: Dict[str, Callable[..., Any]] = {
    "__directorio_actual__": os.getcwd,
    "__entorno__": _env_var,
    "__separador__": lambda: os.sep,
    "__absoluta__": lambda r: os.path.abspath(str(r)),
    "__normaliza__": lambda r: os.path.normpath(str(r)),
    "__une__": lambda a, b: os.path.join(str(a), str(b)),
    "__carpeta_de__": lambda r: os.path.dirname(str(r)),
    "__nombre_de__": lambda r: os.path.basename(str(r)),
    "__es_carpeta__": lambda r: os.path.isdir(str(r)),
    "__es_archivo__": lambda r: os.path.isfile(str(r)),
}
