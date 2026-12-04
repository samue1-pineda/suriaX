"""La clave de un tipo y el Module con su pool garantizado."""

from __future__ import annotations

from .normalize import normalize_v1
from .versions import SCHEMA_V1


def type_key(tipo) -> str:
    """La identidad estructural de un ``Type``: la clave del pool al normalizar.

    Coincide carácter a carácter con ``backend/src/view.cpp::type_key``
    (``web/src/hir/schema.typeKey`` agrupa igual). Un ``inner`` presente pero
    vacío no es un ``inner`` ausente.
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
    """``module`` con pool, para leerlo: un v2 tal cual, un v1 como copia
    normalizada (lo usa la vista legible con ``--hir-schema 1``)."""
    if module.schema_version != SCHEMA_V1:
        return module
    from ..emmit_IR import serialize
    from ..stubs import load_hir_pb2
    copia = load_hir_pb2().Module()
    copia.ParseFromString(serialize(module))
    return normalize_v1(copia)


# 'normalize' necesita _mix y type_key al ejecutar y no puede importarlos al
# cargar sin formar un ciclo.
from . import normalize as _normalize_module  # noqa: E402
_normalize_module._mix = _mix
_normalize_module.type_key = type_key
