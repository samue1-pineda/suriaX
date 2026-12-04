"""v1 -> v2: plegar los tipos inline en un pool."""

from __future__ import annotations

from typing import Dict
from .plans import _recorrer
from .versions import SCHEMA_V1, SchemaV1Error


def _from_pool(pool: list, tid: int):
    if tid >= len(pool):
        raise SchemaV1Error(
            f"type_id {tid} fuera del pool de tipos ({len(pool)} entradas): "
            "el .phir está mal formado")
    return pool[tid]


def normalize_v1(module):
    """Convierte en sitio un ``Module`` del esquema 1 a la forma con pool.

    Construye ``Module.types`` (entrada 0 = sin tipo, sin repetidos) y
    sustituye los tipos inline por índices. ``schema_version`` se conserva
    en 1: para re-serializar hay que ponerle 2. Devuelve el mismo ``module``;
    lanza :class:`SchemaV1Error` si el archivo mezcla los dos esquemas.
    """
    if module.schema_version != SCHEMA_V1:
        raise SchemaV1Error(
            f"solo se normaliza un Module del esquema {SCHEMA_V1} "
            f"(llegó schema_version {module.schema_version})")
    if len(module.types) != 0:
        raise SchemaV1Error(
            f"un .phir del esquema {SCHEMA_V1} no lleva pool de tipos "
            f"('Module.types', {len(module.types)} entradas): el archivo "
            "mezcla los dos esquemas")
    pool = module.types
    vacio = pool.add()                       # 0 = sin tipo
    ids: Dict[str, int] = {type_key(vacio): 0}

    def indice(tipo) -> int:
        clave = type_key(tipo)
        tid = ids.get(clave)
        if tid is None:
            tid = len(pool)
            pool.add().CopyFrom(tipo)
            ids[clave] = tid
        return tid

    def plegar(msg, id_campo: str, inline: str, repetido: bool) -> None:
        if repetido:
            if len(getattr(msg, id_campo)) != 0:
                raise SchemaV1Error(_mix(msg, id_campo))
            tipos = list(getattr(msg, inline))
            msg.ClearField(inline)
            destino = getattr(msg, id_campo)
            for tipo in tipos:
                destino.append(indice(tipo))
            return
        if getattr(msg, id_campo) != 0:
            raise SchemaV1Error(_mix(msg, id_campo))
        if msg.HasField(inline):
            tid = indice(getattr(msg, inline))
            msg.ClearField(inline)
            if tid:
                setattr(msg, id_campo, tid)

    for decl in module.items:
        _recorrer(decl, plegar)
    return module


# 'downgrade' necesita _from_pool al ejecutar y no puede importarlo al
# cargar sin formar un ciclo.
from . import downgrade as _downgrade_module  # noqa: E402
_downgrade_module._from_pool = _from_pool
