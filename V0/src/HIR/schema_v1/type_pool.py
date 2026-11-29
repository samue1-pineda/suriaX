"""La clave de un tipo y el Module con su pool garantizado."""

from __future__ import annotations

from .normalize import normalize_v1
from .versions import SCHEMA_V1


def type_key(tipo) -> str:
    """La identidad ESTRUCTURAL de un ``Type``: la clave del pool al normalizar.

    Es, carácter a carácter, la de ``backend/src/view.cpp::type_key`` (el
    normalizador C++ deduplica con ella); ``web/src/hir/schema.typeKey``
    agrupa igual salvo que escribe el tipo vacío como ``""``. Distingue lo
    mismo que los bytes del ``Type``: un ``inner`` presente pero vacío no es
    un ``inner`` ausente.
    """
    interior = type_key(tipo.inner) if tipo.HasField("inner") else ""
    argumentos = ",".join(type_key(a) for a in tipo.args)
    return (f"{int(tipo.kind)}:{tipo.name}:{1 if tipo.mut else 0}:"
            f"({interior}):[{argumentos}]")


def _mix(msg, campo: str) -> str:
    return (f"un .phir del esquema {SCHEMA_V1} no lleva índices de tipo, y "
            f"'{msg._desc.name}.{campo}' trae uno: el archivo mezcla los dos "
            "esquemas")


def with_type_pool(module):
    """``module`` en la forma de hoy (con pool), para quien necesita LEERLO.

    Un v2 se devuelve tal cual; de un v1 se devuelve una copia normalizada (el
    original no se toca). Lo usa la vista legible del emisor con
    ``--hir-schema 1``.
    """
    if module.schema_version != SCHEMA_V1:
        return module
    from ..emmit_IR import serialize
    from ..stubs import load_hir_pb2
    copia = load_hir_pb2().Module()
    copia.ParseFromString(serialize(module))
    return normalize_v1(copia)


# Nombres que archivos anteriores de este paquete usan al ejecutar y que
# no podían importar al cargar sin formar un ciclo: se los da este archivo.
from . import normalize as _normalize_module  # noqa: E402
_normalize_module._mix = _mix
_normalize_module.type_key = type_key
