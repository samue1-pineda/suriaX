"""v2 -> v1: desplegar el pool de tipos en tipos inline."""

from __future__ import annotations

from .plans import _recorrer
from .versions import SCHEMA_V1, SCHEMA_V2, SchemaV1Error


# --------------------------------------------------------------------------- #
# esquema 2 -> esquema 1 (el emisor, '--hir-schema 1')
# --------------------------------------------------------------------------- #

def to_schema_v1(module):
    """Devuelve el MISMO programa en el esquema 1, sin tocar ``module``.

    ``module`` es un ``Module`` del esquema 2 (lo que construye
    ``emmit_IR.build_module``). Se trabaja sobre una copia profunda —se
    serializa y se vuelve a leer—: el emisor puede seguir usando el original
    (por ejemplo para la vista legible), y desplegar no puede alterarlo.
    """
    from ..emmit_IR import serialize
    from ..stubs import load_hir_pb2

    if module.schema_version != SCHEMA_V2:
        raise SchemaV1Error(
            f"solo se despliega un Module del esquema {SCHEMA_V2} "
            f"(llegó schema_version {module.schema_version})")
    copia = load_hir_pb2().Module()
    copia.ParseFromString(serialize(module))
    pool = list(copia.types)

    def desplegar(msg, id_campo: str, inline: str, repetido: bool) -> None:
        if repetido:
            for tid in getattr(msg, id_campo):
                getattr(msg, inline).add().CopyFrom(_from_pool(pool, tid))
            msg.ClearField(id_campo)
            return
        tid = getattr(msg, id_campo)
        if tid:
            getattr(msg, inline).CopyFrom(_from_pool(pool, tid))
        msg.ClearField(id_campo)

    for decl in copia.items:
        _recorrer(decl, desplegar)
    copia.ClearField("types")
    copia.schema_version = SCHEMA_V1
    return copia
