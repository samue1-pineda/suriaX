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


# --------------------------------------------------------------------------- #
# esquema 1 -> forma del esquema 2 (los lectores, al cargar)
# --------------------------------------------------------------------------- #

def normalize_v1(module):
    """Convierte EN SITIO un ``Module`` del esquema 1 a la forma de hoy.

    Construye ``Module.types`` desde los tipos inline (con la entrada 0 vacía
    = "sin tipo", y sin repetir: dos tipos iguales comparten entrada, igual
    que en el emisor) y pone cada índice en su sitio; los inline se quitan.
    ``schema_version`` se CONSERVA en 1: dice qué se leyó, y ningún consumidor
    decide nada por ella después de cargar. (Quien quiera re-serializar el
    resultado tiene que ponerle 2: con 1 y un pool sería un archivo que mezcla
    los dos esquemas, y los lectores lo rechazan; no se degrada en silencio.)

    Devuelve el mismo ``module``. Lanza :class:`SchemaV1Error` si el archivo
    mezcla los dos esquemas.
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


# Nombres que archivos anteriores de este paquete usan al ejecutar y que
# no podían importar al cargar sin formar un ciclo: se los da este archivo.
from . import downgrade as _downgrade_module  # noqa: E402
_downgrade_module._from_pool = _from_pool
