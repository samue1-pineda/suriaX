"""Resolución de rutas: de un nombre de import a un archivo o carpeta en disco.

Solo localiza (``os.path.isfile``), sin listar directorios. Orden de
búsqueda: el directorio del fuente, la carpeta que contiene a su paquete,
``libraries.libsrx_paths`` (relativas a la raíz del proyecto) y la stdlib
del compilador. Ver ``docs/source/internals/linker.md``.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import List, Optional, Tuple

# espejo del default de 'libraries.libsrx_paths' (compiler/config/yaml_config):
# el linker no importa compiler.config
_DEFAULT_PATHS: Tuple[str, ...] = ("./lib",)

#: Variable de entorno que fija dónde vive la stdlib (para un compilador
#: instalado fuera de su árbol de fuentes).
STDLIB_ENV = "SURIAX_STDLIB"


def stdlib_path() -> Optional[str]:
    """La ``stdlib/`` que trae el compilador, o ``None`` si no está.

    ``SURIAX_STDLIB`` si está definida; si no, ``<raiz>/stdlib`` relativa a
    este archivo. No sale de la configuración del proyecto.
    """
    desde_entorno = os.environ.get(STDLIB_ENV)
    if desde_entorno:
        ruta = os.path.abspath(os.path.expanduser(desde_entorno))
        return ruta if os.path.isdir(ruta) else None
    # <raiz>/compiler/linker/resolver.py -> <raiz>
    raiz = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    ruta = os.path.join(raiz, "stdlib")
    return ruta if os.path.isdir(ruta) else None

#: prefijo de una ruta dentro de la stdlib en el HIR (ver :func:`ruta_publica`)
PREFIJO_STDLIB = "<stdlib>/"


def ruta_publica(path: str, config: Optional[dict]) -> str:
    """La ruta de una librería tal como viaja en el HIR (``Module.source_file``).

    Reproducible entre máquinas: ``<stdlib>/IO/main.libsrx`` dentro de la
    stdlib, relativa a la raíz dentro del proyecto (``lib/calc.libsrx``) y
    absoluta fuera de los dos. Siempre con ``/``.
    """
    absoluta = os.path.abspath(path)
    stdlib = stdlib_path()
    raiz = (config or {}).get("_root")
    for base, prefijo in ((stdlib, PREFIJO_STDLIB), (raiz, "")):
        if not base:
            continue
        base = os.path.abspath(base)
        if os.path.normcase(absoluta).startswith(os.path.normcase(base) + os.sep):
            return prefijo + absoluta[len(base) + 1:].replace(os.sep, "/")
    return absoluta.replace(os.sep, "/")


LIBSRX_EXT = ".libsrx"
SRCX_EXT = ".srcx"

#: Nombre canónico del archivo padre de un paquete (convención).
PACKAGE_PARENT = "main" + LIBSRX_EXT


@dataclass(slots=True, frozen=True)
class Found:
    """Resultado de :func:`find_library`.

    ``kind``: ``"libsrx"`` (archivo suelto), ``"package"`` (carpeta) o
    ``"srcx"`` (fuente usado como librería, con NOTA). ``parent``, solo en
    ``"package"``: el archivo padre ya localizado.
    """
    path: str
    kind: str
    parent: Optional[str] = None


def _project_resolve(config: Optional[dict], path: str) -> str:
    """Ruta relativa -> anclada a ``config['_root']`` (o al CWD sin él).

    Copia de ``compiler/config/yaml_config.resolve_path``: el linker no
    importa ``compiler.config``."""
    path = os.path.expanduser(path)
    if os.path.isabs(path):
        return path
    root = (config or {}).get("_root") or os.getcwd()
    return os.path.normpath(os.path.join(root, path))


def search_paths(source_path: Optional[str], config: Optional[dict]) -> List[str]:
    """Rutas de búsqueda, en orden y sin duplicados: directorio del fuente,
    carpeta que contiene a su paquete (si está dentro de uno), rutas de la
    configuración (relativas a la raíz del proyecto) y la stdlib."""
    paths: List[str] = []
    if source_path:
        propio = os.path.dirname(os.path.abspath(source_path))
        paths.append(propio)
        # dentro de un paquete: para que un submódulo encuentre a su hermano
        # ('pk/b.libsrx' -> '#import pk.a')
        raiz = _raiz_de_paquete(propio)
        if raiz is not None:
            paths.append(raiz)
    configured = None
    if config is not None:
        configured = (config.get("libraries") or {}).get("libsrx_paths")
    for p in configured if configured else _DEFAULT_PATHS:
        paths.append(_project_resolve(config, p))
    stdlib = stdlib_path()
    if stdlib is not None:
        paths.append(stdlib)
    vistas: set = set()
    return [p for p in paths if not (p in vistas or vistas.add(p))]


def _raiz_de_paquete(directorio: str) -> Optional[str]:
    """La carpeta que contiene al paquete más externo que envuelve a
    ``directorio``, o ``None`` si no está dentro de un paquete."""
    actual = directorio
    raiz = None
    while package_parent(actual, os.path.basename(actual)) is not None:
        raiz = os.path.dirname(actual)
        if raiz == actual:        # llegó a la raíz del sistema de archivos
            break
        actual = raiz
    return raiz


def _name_candidates(lib: str) -> Tuple[str, ...]:
    """``lib`` y su versión en minúsculas, sin duplicar el stat si coinciden."""
    lower = lib.lower()
    return (lib,) if lib == lower else (lib, lower)


def package_parent(dir_path: str, folder_name: str) -> Optional[str]:
    """Archivo padre de la carpeta-paquete ``dir_path``, o ``None``.

    Orden: ``main.libsrx`` y ``<carpeta>.libsrx``. Máximo 2 stats.
    """
    candidate = os.path.join(dir_path, PACKAGE_PARENT)
    if os.path.isfile(candidate):
        return candidate
    candidate = os.path.join(dir_path, folder_name + LIBSRX_EXT)
    if os.path.isfile(candidate):
        return candidate
    return None


def same_file(a: str, b: str) -> bool:
    """¿``a`` y ``b`` nombran el mismo archivo? (absolutas, y sin distinguir
    mayúsculas donde el sistema no las distingue)."""
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def find_library(lib: str, paths: List[str], *,
                 packages_only: bool = False,
                 skip: Optional[str] = None) -> Optional[Found]:
    """Localiza ``lib`` en ``paths`` y devuelve un :class:`Found`, o ``None``.

    Orden de preferencia por base: archivo ``.libsrx`` > paquete > ``.srcx``.

    ``packages_only``: un import punteado (``io.string``) solo lo satisface
    un paquete; los archivos homónimos se ignoran.

    ``skip``: el archivo que importa, que nunca es la librería que pide (la
    búsqueda sigue y encuentra, por ejemplo, la de la stdlib).
    """
    names = _name_candidates(lib)
    for base in paths:
        if not packages_only:
            for name in names:
                candidate = os.path.join(base, name + LIBSRX_EXT)
                if os.path.isfile(candidate) and not (skip and same_file(candidate, skip)):
                    return Found(os.path.abspath(candidate), "libsrx")
        for name in names:
            dir_path = os.path.join(base, name)
            parent = package_parent(dir_path, name)
            if parent is not None:
                return Found(os.path.abspath(dir_path), "package",
                             os.path.abspath(parent))
        if not packages_only:
            for name in names:
                candidate = os.path.join(base, name + SRCX_EXT)
                if os.path.isfile(candidate) and not (skip and same_file(candidate, skip)):
                    return Found(os.path.abspath(candidate), "srcx")
    return None


__all__ = [
    "Found", "search_paths", "find_library", "package_parent", "ruta_publica",
    "same_file",
    "PACKAGE_PARENT", "LIBSRX_EXT", "SRCX_EXT",
]
