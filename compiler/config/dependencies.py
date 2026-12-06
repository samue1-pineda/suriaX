"""Detección de plataforma y del toolchain, y verificación de dependencias opcionales (pyyaml, protobuf, pybind11)."""

from __future__ import annotations

import os
import platform
import shutil
import sys
from typing import Optional

# --------------------------------------------------------------------------- #
# plataforma
# --------------------------------------------------------------------------- #
IS_WIN32 = sys.platform.startswith("win32")
IS_LINUX = sys.platform.startswith("linux")
IS_MACOS = sys.platform.startswith("darwin")

IS_WEB = False
"""Modo playground (target wASM).

Algunas funciones, flags y métodos no deben activarse si ``IS_WEB`` es
verdadero (p. ej. el acceso al sistema de archivos local o la invocación de
toolchains nativos). En la build del playground este flag pasa a ``True`` y
el target por defecto es ``wasm``.
"""


# --------------------------------------------------------------------------- #
# dependencias
# --------------------------------------------------------------------------- #
class DependencyError(RuntimeError):
    """Una dependencia obligatoria del compilador no está disponible."""


def _check_python_module(module: str) -> Optional[str]:
    """Devuelve la versión del módulo si está instalado, o ``None`` si falta."""
    try:
        mod = __import__(module)
    except ImportError:
        return None
    return getattr(mod, "__version__", "desconocida")


def check_dependencies() -> dict[str, dict]:
    """Verifica las dependencias y devuelve un reporte, sin abortar.

    ``{nombre: {"ok", "detail", "install", "optional", "use"}}``; ``use`` dice
    para qué sirve una opcional. Para abortar, :func:`ensure_dependencies`.
    """
    report: dict[str, dict] = {}

    # (módulo, nombre pip, None si es obligatoria o para qué sirve si es
    # opcional). protobuf solo es la referencia de una prueba cruzada del
    # codec; pybind11 solo construye los módulos nativos del intérprete
    for mod, pip_name, optional in (
        ("google.protobuf", "protobuf",
         "solo la comprobacion cruzada del codec del HIR "
         "(test_hir_reproducible); sin el, todo lo demas funciona igual"),
        ("pybind11", "pybind11",
         "solo para construir los modulos nativos (memory_c...); sin ellos "
         "el interprete usa su version en Python"),
        ("yaml", "pyyaml", None),
    ):
        version = _check_python_module(mod)
        report[pip_name] = {
            "ok": version is not None,
            "detail": f"version {version}" if version else "no instalado",
            "install": f"pip install {pip_name}  (o: pip install -r requirements.txt)",
            "optional": optional is not None,
            "use": optional or "",
        }

    return report


def ensure_dependencies(*, required: Optional[set[str]] = None) -> None:
    """Verifica las dependencias y lanza :class:`DependencyError` si falta alguna.

    :param required: subconjunto a exigir (por nombre pip); ``None`` = todas.
    """
    report = check_dependencies()
    if required is not None:
        report = {k: v for k, v in report.items() if k in required}

    missing = {k: v for k, v in report.items() if not v["ok"]}
    if not missing:
        return

    lines = ["faltan dependencias necesarias para esta operacion:\n"]
    for name, info in missing.items():
        lines.append(f"  - {name}: {info['detail']}")
        lines.append(f"      -> {info['install']}")
    lines.append("\nver docs/source/getting_started.md para mas detalles.")
    raise DependencyError("\n".join(lines))


# --------------------------------------------------------------------------- #
# rutas y estimaciones de toolchain (consumidas por yaml_config.py)
# --------------------------------------------------------------------------- #
def detect_target_triple() -> str:
    """Mejor estimación del target-triple de la máquina, deducida de la
    plataforma y la arquitectura sin lanzar ningún subproceso."""
    if IS_WEB:
        return "wasm32-unknown-unknown"
    if IS_WIN32:
        return "x86_64-pc-windows-msvc"
    if IS_MACOS:
        return "arm64-apple-darwin"
    return "x86_64-unknown-linux-gnu"


def default_artifact() -> str:
    """Extensión del artefacto del backend según la plataforma/target."""
    if IS_WEB:
        return "wasm"
    if IS_WIN32:
        return "exe"
    return "o"  # Linux/otros: objeto, luego enlazado por el linker


def detect_linker() -> str:
    """Mejor estimación del linker del sistema (vacío si no se detecta)."""
    if IS_WEB:
        return "wasm-ld"
    for name in ("ld.lld", "lld", "ld", "link" if IS_WIN32 else "ld"):
        found = shutil.which(name)
        if found:
            return found
    return ""


def detect_cxx() -> str:
    """El compilador de C++ del sistema para ``#extern cpp``, o ``""``: ``CXX``
    si está definida; si no, los habituales."""
    desde_entorno = os.environ.get("CXX")
    if desde_entorno:
        return shutil.which(desde_entorno) or ""
    for name in ("g++", "clang++"):
        found = shutil.which(name)
        if found:
            return found
    return ""


def detect_cc() -> str:
    """El compilador de C del sistema, o ``""`` (espejo de :func:`detect_cxx`)."""
    desde_entorno = os.environ.get("CC")
    if desde_entorno:
        return shutil.which(desde_entorno) or ""
    for name in ("gcc", "clang", "cc"):
        found = shutil.which(name)
        if found:
            return found
    return ""


def machine_arch() -> str:
    return platform.machine()


__all__ = [
    "IS_WIN32", "IS_LINUX", "IS_MACOS", "IS_WEB",
    "DependencyError", "check_dependencies", "ensure_dependencies",
    "detect_target_triple", "default_artifact", "detect_linker", "machine_arch",
    "detect_cxx", "detect_cc",
]
