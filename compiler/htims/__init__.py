"""HTIMS: descubre las extensiones del proyecto (hooks declarados por el usuario) antes del léxico.

Sin manifiesto ni entradas ``extensions:`` cuesta un ``stat`` y no emite
nada. No importa nada del frontend y nunca ejecuta el ``.py`` del usuario.
Diseño en ``docs/source/internals/linker.md``.

Uso::

    from compiler.htims import discover, build
    extensions, errors = discover(config)            # config trae '_root'
    extensions, errors = build("/ruta/al/proyecto")  # sin config
"""

from __future__ import annotations

from typing import List, Optional, Tuple

from .declarations import HookDecl, scan_file, scan_files
from .decl import HookSpec, hook, signature, signature_extends
from .errors import ExtensionError, Location
from .manifest import MANIFEST_FNAME, Manifest
from .registry import ExtensionModule, ExtensionSet, build

#: clave del ``ExtensionSet`` en la configuración cargada (el ``_`` marca un
#: valor resuelto en memoria, no escrito en el yaml).
CONFIG_KEY = "_extensions"


def discover(config: dict) -> Tuple[Optional[ExtensionSet], List[ExtensionError]]:
    """Descubre las extensiones del proyecto descrito por ``config``.

    Lee ``config['_root']`` y la lista ``extensions:`` del yaml, y deja en
    ``config`` (en memoria, nunca en disco): ``_extensions`` (el
    :class:`ExtensionSet` o ``None``), ``project`` si la extensión lo
    declara y ``extensions`` materializada (lo que muestra
    ``--emit-extensions``). Devuelve ``(ExtensionSet | None, errores)``.
    """
    root = config.get("_root")
    if not root:
        return None, []

    extensions, errors = build(
        root,
        config_entries=config.get("extensions") or (),
        config_project=config.get("project") or "",
    )
    config[CONFIG_KEY] = extensions
    if extensions is not None:
        if extensions.project:
            config["project"] = extensions.project
        config["extensions"] = extensions.config_entries()
    return extensions, errors


def of(config: dict) -> Optional[ExtensionSet]:
    """El ``ExtensionSet`` ya descubierto de una configuración, o ``None``."""
    return config.get(CONFIG_KEY)


__all__ = [
    "CONFIG_KEY", "MANIFEST_FNAME",
    "ExtensionError", "ExtensionModule", "ExtensionSet", "HookDecl",
    "HookSpec", "Location", "Manifest",
    "build", "discover", "hook", "of", "scan_file", "scan_files",
    "signature", "signature_extends",
]
