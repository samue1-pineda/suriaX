"""Canal --emit-extensions: las extensiones HTIMS del proyecto."""

from __future__ import annotations

import compiler.htims as htims
from typing import Optional
from ..options import EXIT_EXTENSION_ERROR, EXIT_OK
from ..pipeline import load_config


def emit_extensions(source_path: Optional[str]) -> tuple[dict, int]:
    """Vuelca a stdout, en JSON, lo que la capa HTIMS descubrio del proyecto.

    Es la ventana a una fase que de otro modo es invisible: que hooks declara
    el usuario, en que archivo, con que firma, y que lineas puede copiar a su
    '.suriaX_config.yaml'. Sin extensiones emite un objeto vacio, no un error
    -- no tenerlas es lo normal.

    exit 0 siempre que la consulta se pueda responder; 4 si el manifiesto o
    alguna declaracion tienen errores (mismo codigo que la compilacion).
    """
    config = load_config(source_path)
    extensions, errors = htims.discover(config)
    payload = {
        "root": config.get("_root"),
        "project": config.get("project") or "",
        "extensions": extensions.to_dict() if extensions is not None else None,
        "config_entries": config.get("extensions") or [],
        "diagnostics": [err.to_dict() for err in errors],
    }
    return payload, (EXIT_EXTENSION_ERROR if errors else EXIT_OK)
