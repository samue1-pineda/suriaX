"""Canal --emit-extensions: las extensiones HTIMS del proyecto."""

from __future__ import annotations

import compiler.htims as htims
from typing import Optional
from ..options import EXIT_EXTENSION_ERROR, EXIT_OK
from ..pipeline import load_config


def emit_extensions(source_path: Optional[str]) -> tuple[dict, int]:
    """Lo que HTIMS descubrió del proyecto, como dict para ``--emit-extensions``.

    Devuelve ``(datos, código)``: sin extensiones, un objeto vacío y 0; 4 si
    el manifiesto o una declaración tienen errores.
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
