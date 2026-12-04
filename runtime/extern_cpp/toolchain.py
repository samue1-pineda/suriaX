"""El compilador de C++ y sus banderas (config, $CXX, SURIAX_CPP_FLAGS)."""

from __future__ import annotations

import os
import shutil
import sys
from typing import List, Optional


def _cpp_standard() -> str:
    """El estándar de C++ del proyecto: ``CXX_STANDARD`` de ``version.py``, el mismo que lee CMake."""
    import sys
    # la raíz del repositorio, tres niveles arriba
    raiz = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if raiz not in sys.path:
        sys.path.insert(0, raiz)
    from version import CXX_STANDARD
    return CXX_STANDARD


#: Variable de entorno con banderas extra de esta máquina para el compilador
#: de C++ (``SURIAX_CPP_FLAGS="-lX11 -lm"``); se suman a las del yaml.
FLAGS_ENV = "SURIAX_CPP_FLAGS"


def _compilador(config: Optional[dict], lenguaje: str) -> Optional[str]:
    """El compilador a usar para ``lenguaje`` (``"cpp"`` o ``"c"``), o ``None``.

    Orden: ``toolchain.cxx_compiler``/``c_compiler`` del yaml, ``CXX``/``CC``
    y, si no, el que esté instalado. Uno escrito a mano se usa tal cual: si no
    existe se devuelve ``None`` en vez de caer en otro en silencio.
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
    """Las banderas del usuario para ``lenguaje``: rutas de cabeceras, las del yaml y :data:`FLAGS_ENV`, sumadas."""
    toolchain = (config or {}).get("toolchain") or {}
    flags: List[str] = []
    for ruta in toolchain.get("include_c_paths") or []:
        flags.append(f"-I{ruta}")
    clave = "cxx_flags" if lenguaje == "cpp" else "c_flags"
    flags.extend(toolchain.get(clave) or [])
    # un bloque de C++ que usa una librería de C (OpenGL, X11...) necesita
    # sus banderas de enlazado
    if lenguaje == "cpp":
        flags.extend(toolchain.get("c_flags") or [])
    flags.extend(os.environ.get(FLAGS_ENV, "").split())
    return flags
