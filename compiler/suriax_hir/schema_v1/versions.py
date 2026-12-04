"""Las versiones de esquema y los campos de tipo que cambian entre ellas."""

from __future__ import annotations

from typing import Dict, Tuple


#: el esquema de tipos INLINE (sin pool).
SCHEMA_V1 = 1


#: el esquema del pool de tipos (el que se emite por defecto).
SCHEMA_V2 = 2


#: los que el emisor sabe escribir (``--hir-schema``).
EMITTABLE_SCHEMAS: Tuple[int, ...] = (SCHEMA_V1, SCHEMA_V2)


#: mensaje -> sus campos de tipo, como ``(campo índice, campo inline,
#: repetido)``. Los inline del esquema 1 conservan su tag original; los de
#: ``LambdaExpr`` y ``EnumItem`` nacieron después y llevan un tag nuevo (ver
#: ``hir.proto``). ``SizeofExpr.type``, ``CastExpr.type``,
#: ``CatchClause.type`` y la ``SymbolTable`` siempre fueron inline.
TYPE_FIELDS: Dict[str, Tuple[Tuple[str, str, bool], ...]] = {
    "Expr": (("type_id", "restype", False),),
    "VarDecl": (("type_id", "type", False),),
    "Parameter": (("type_id", "type", False),),
    "FunctionDecl": (("return_type_id", "return_type", False),),
    "Field": (("type_id", "type", False),),
    "LambdaExpr": (("return_type_id", "return_type", False),),
    "EnumItem": (("payload_type_ids", "payload_types", True),),
}


class SchemaV1Error(ValueError):
    """Un ``.phir`` que no se puede convertir entre los esquemas 1 y 2."""
