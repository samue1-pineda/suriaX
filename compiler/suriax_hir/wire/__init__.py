"""Lector y emisor del *wire format* de protobuf — cero dependencias.

Contraparte en Python de ``web/src/hir/wire.ts`` + ``encode.ts``, y por las
mismas razones (ver la cabecera de :mod:`schema`): el ``.phir`` es un formato
de bytes estable y bien documentado, y leerlo no debería costar ni un
``protoc`` en el sistema ni un ``google.protobuf`` de pip cuya versión tenga
que concordar con él.

Lo que se implementa es el subconjunto que usa ``hir.proto`` y nada más:
varints, campos delimitados por longitud, ``double``, ``repeated`` (con el
empaquetado por defecto de proto3 para los escalares), ``oneof`` y
``map<string, M>``. Los grupos, las extensiones, ``Any`` y la reflexión no
existen aquí — son el 90% de un runtime genérico y este esquema no los toca.

La API de los mensajes imita la del stub generado en lo que el proyecto
realmente usa (``HasField``, ``WhichOneof``, ``SetInParent``, ``add``,
``extend``, ``ParseFromString``, ``SerializeToString`` y el acceso por
atributo), para que sustituirlo no obligue a tocar ni el emisor ni ningún
lector.

**PRESENCIA**: en proto3 solo la tienen los mensajes y los miembros de un
``oneof``; un escalar ausente y uno con su valor por defecto son
indistinguibles. Por eso ``msg.sub`` devuelve un submensaje VACÍO sin
marcarlo presente, y solo escribir en él (o llamar a ``SetInParent``) lo
marca — exactamente como el stub. Sin esa pereza, leer un campo opcional lo
crearía, y el ``.phir`` engordaría con mensajes vacíos que nadie escribió.
"""

# Este paquete reemplaza al modulo wire.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .varint import _WIRE_VARINT, _WIRE_F64, _WIRE_BYTES, _WIRE_F32, _WIRE_DE, DecodeError, _write_varint, _read_varint, _signed
from .containers import _Repeated, RepeatedScalar, RepeatedMessage, MapField
from .scalars import _tag, _bytes_field, _write_scalar, _read_scalar, _read_map_entry, _skip
from .message import Message
from .text_format import _ESCAPES, _quoted, _scalar_text, message_to_text

__all__ = ["Message", "DecodeError", "SchemaError", "message_to_text"]
