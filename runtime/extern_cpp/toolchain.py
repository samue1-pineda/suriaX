"""El compilador de C++ y sus banderas (config, $CXX, SURIAX_CPP_FLAGS)."""

from __future__ import annotations

import os
import shutil
import sys
from typing import List, Optional


def _cpp_standard() -> str:
    """El estándar de C++ ÚNICO del proyecto (``CXX_STANDARD`` de
    ``version.py``, la misma fuente que lee CMake). Un bloque ``#extern cpp``
    compilado en otro estándar que el backend que lo enlace es un conflicto
    que compila y falla después."""
    import sys
    # runtime/extern_cpp/toolchain.py -> la raíz del repositorio, tres niveles arriba
    raiz = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if raiz not in sys.path:
        sys.path.insert(0, raiz)
    from version import CXX_STANDARD
    return CXX_STANDARD


#: Variable de entorno con banderas extra para el compilador de C++
#: (``SURIAX_CPP_FLAGS="-lX11 -lm"``). La vía normal es
#: ``toolchain.cxx_flags`` del yaml; esta existe porque las banderas de
#: enlazado son de la MÁQUINA, no del proyecto —la misma librería necesita
#: ``-lX11`` la use quien la use— y porque el yaml requiere ``pyyaml``, que
#: es opcional: sin él no habría forma de enlazar nada.
FLAGS_ENV = "SURIAX_CPP_FLAGS"


def _compilador(config: Optional[dict], lenguaje: str) -> Optional[str]:
    """El compilador a usar para ``lenguaje`` (``"cpp"`` o ``"c"``).

    Orden: lo que el proyecto ESCRIBIÓ en su yaml
    (``toolchain.cxx_compiler`` / ``toolchain.c_compiler``), la variable de
    entorno de siempre (``CXX``/``CC``) y, si no, el que esté instalado.

    Un compilador escrito a mano se usa TAL CUAL y no se busca otro: si
    alguien apunta a un compilador concreto es porque los demás no le sirven,
    y caer en otro en silencio produciría un binario distinto del que pidió.

    Traer código de C++ exige un COMPILADOR, no un sistema de build: aquí no
    se genera un CMake ni un Makefile, se invoca lo que el usuario ya tiene.
    """
    toolchain = (config or {}).get("toolchain") or {}
    clave = "cxx_compiler" if lenguaje == "cpp" else "c_compiler"
    escrito = (toolchain.get(clave) or "").strip()
    if escrito:
        return escrito if (os.path.isabs(escrito) or shutil.which(escrito)) \
            else None
    variable = "CXX" if lenguaje == "cpp" else "CC"
    desde_entorno = os.environ.get(variable)
    if desde_entorno:
        return desde_entorno if shutil.which(desde_entorno) else None
    for nombre in (("g++", "clang++") if lenguaje == "cpp"
                   else ("gcc", "clang", "cc")):
        if shutil.which(nombre):
            return nombre
    return None


def _banderas(config: Optional[dict], lenguaje: str) -> List[str]:
    """Las banderas del usuario para ``lenguaje``, en un solo sitio.

    Tres fuentes y todas se SUMAN, porque responden a preguntas distintas:
    las rutas de cabeceras dicen dónde están los ``#include``, las banderas
    del yaml son las del proyecto y la variable de entorno es la de esta
    máquina o esta corrida.
    """
    toolchain = (config or {}).get("toolchain") or {}
    flags: List[str] = []
    for ruta in toolchain.get("include_c_paths") or []:
        flags.append(f"-I{ruta}")
    clave = "cxx_flags" if lenguaje == "cpp" else "c_flags"
    flags.extend(toolchain.get(clave) or [])
    # Un bloque de C++ que use una librería de C (OpenGL, X11...) necesita
    # sus banderas de enlazado igual: 'c_flags' se suma también al enlazar
    # C++, que es donde de verdad hacen falta.
    if lenguaje == "cpp":
        flags.extend(toolchain.get("c_flags") or [])
    flags.extend(os.environ.get(FLAGS_ENV, "").split())
    return flags
