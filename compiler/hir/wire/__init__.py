"""Lector y emisor del *wire format* de protobuf para el HIR, sin dependencias.

Implementa solo lo que usa ``hir.proto`` (varints, campos delimitados,
``double``, ``repeated`` empaquetado, ``oneof``, ``map<string, M>``) con la
API del stub generado que usa el proyecto (``HasField``, ``WhichOneof``,
``SetInParent``, ``add``, ``ParseFromString``, ``SerializeToString``...).
La presencia es perezosa: leer ``msg.sub`` no lo marca presente; escribir en
él o ``SetInParent`` sí. Ver ``docs/source/internals/hir.md``.
"""

from __future__ import annotations

from .varint import _WIRE_VARINT, _WIRE_F64, _WIRE_BYTES, _WIRE_F32, _WIRE_DE, DecodeError, _write_varint, _read_varint, _signed
from .containers import _Repeated, RepeatedScalar, RepeatedMessage, MapField
from .scalars import _tag, _bytes_field, _write_scalar, _read_scalar, _read_map_entry, _skip
from .message import Message
from .text_format import _ESCAPES, _quoted, _scalar_text, message_to_text

__all__ = ["Message", "DecodeError", "SchemaError", "message_to_text"]
