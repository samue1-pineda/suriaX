"""Leer un .phir: bytes -> Module, con el esquema comprobado (y el 1 normalizado)."""

from __future__ import annotations

from compiler.hir.schema_v1 import SCHEMA_V1, SchemaV1Error, normalize_v1
from compiler.hir.stubs import load_hir_pb2


#: Versiones de esquema que este lector acepta; el 1 se normaliza al 2 al cargar.
SUPPORTED_SCHEMA_VERSIONS: frozenset[int] = frozenset({1, 2})


class HIRLoadError(RuntimeError):
    """El ``.phir`` no pudo cargarse: bytes corruptos o esquema no soportado."""


def load_module(path: str):
    """Lee ``path`` (``.phir``) y devuelve el ``Module`` validado y en esquema 2.

    :class:`HIRLoadError` si los bytes no parsean o el esquema no está soportado.
    """
    pb = load_hir_pb2()
    module = pb.Module()
    try:
        with open(path, "rb") as fh:
            module.ParseFromString(fh.read())
    except OSError as exc:
        raise HIRLoadError(f"no se pudo leer '{path}': {exc}") from exc
    except Exception as exc:  # DecodeError: protobuf corrupto / no es un .phir
        raise HIRLoadError(
            f"'{path}' no contiene un Module HIR válido: {exc}"
        ) from exc

    if module.schema_version not in SUPPORTED_SCHEMA_VERSIONS:
        supported = ", ".join(str(v) for v in sorted(SUPPORTED_SCHEMA_VERSIONS))
        raise HIRLoadError(
            f"schema_version {module.schema_version} no soportada por este "
            f"intérprete (soportadas: {supported}). Regenera el .phir con un "
            "frontend compatible o actualiza el intérprete."
        )
    if module.schema_version == SCHEMA_V1:
        try:
            normalize_v1(module)
        except SchemaV1Error as exc:
            raise HIRLoadError(f"'{path}': {exc}") from exc
    return module
