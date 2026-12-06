"""v2 -> v1: desplegar el pool de tipos en tipos inline."""

from __future__ import annotations

from .plans import _recorrer
from .versions import SCHEMA_V1, SCHEMA_V2, SchemaV1Error


def to_schema_v1(module):
    """El mismo programa en el esquema 1, como copia; ``module`` (esquema 2)
    no se toca. Lanza :class:`SchemaV1Error` si ``module`` no es del 2."""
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
                getattr(msg, inline).add().CopyFrom(_normalize._from_pool(pool, tid))
            msg.ClearField(id_campo)
            return
        tid = getattr(msg, id_campo)
        if tid:
            getattr(msg, inline).CopyFrom(_normalize._from_pool(pool, tid))
        msg.ClearField(id_campo)

    for decl in copia.items:
        _recorrer(decl, desplegar)
    copia.ClearField("types")
    copia.schema_version = SCHEMA_V1
    return copia


from . import normalize as _normalize  # noqa: E402  (al final: el ciclo se cierra con el módulo ya completo)
