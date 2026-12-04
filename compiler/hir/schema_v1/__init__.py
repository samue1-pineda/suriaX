"""El esquema 1 del HIR (tipos inline, sin pool): emitirlo y normalizarlo al 2.

:func:`to_schema_v1` despliega el pool de un ``Module`` del esquema 2
(``--hir-schema 1``); :func:`normalize_v1` lo pliega al cargar un ``.phir``
del 1. Un archivo que mezcla los dos esquemas se rechaza con
:class:`SchemaV1Error`. Ver ``docs/source/internals/hir.md``.
"""

from __future__ import annotations

from .versions import SCHEMA_V1, SCHEMA_V2, EMITTABLE_SCHEMAS, TYPE_FIELDS, SchemaV1Error
from .plans import _Step, _plans, _build_plans, _plan, _recorrer
from .downgrade import to_schema_v1
from .normalize import _from_pool, normalize_v1
from .type_pool import type_key, _mix, with_type_pool

__all__ = ["SCHEMA_V1", "SCHEMA_V2", "EMITTABLE_SCHEMAS", "TYPE_FIELDS", "SchemaV1Error", "to_schema_v1", "normalize_v1", "with_type_pool", "type_key"]
