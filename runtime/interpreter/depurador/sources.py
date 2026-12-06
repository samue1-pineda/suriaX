"""De qué fuente viene un nodo del HIR."""

from __future__ import annotations

import os


def fuente_de(unidad) -> str:
    """El archivo fuente real de una unidad cargada (el ``.phir`` guarda su ruta pública)."""
    publica = unidad.module.source_file or unidad.path
    if os.path.isabs(publica):
        return publica
    try:
        from compiler.linker.resolver import PREFIJO_STDLIB, stdlib_path
    except ImportError:         # el intérprete suelto, sin el compilador
        PREFIJO_STDLIB, stdlib_path = "<stdlib>/", lambda: None
    if publica.startswith(PREFIJO_STDLIB):
        base = stdlib_path()
        if base:
            return os.path.join(base, publica[len(PREFIJO_STDLIB):])
    # relativa: junto al .phir de la unidad o, si no está, tal cual
    junto = os.path.join(os.path.dirname(os.path.abspath(unidad.path)), publica)
    return junto if os.path.isfile(junto) else publica
