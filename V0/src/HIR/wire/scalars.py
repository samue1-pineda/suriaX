"""Escribir y leer escalares y entradas de un mapa."""

from __future__ import annotations

import struct
from typing import Any
from ..schema import Field, SCALARS, Schema
from .varint import DecodeError, _WIRE_BYTES, _WIRE_F32, _WIRE_F64, _WIRE_VARINT, _read_varint, _signed, _write_varint


# --------------------------------------------------------------------------- #
# auxiliares de bajo nivel
# --------------------------------------------------------------------------- #

def _tag(salida: bytearray, numero: int, tipo_wire: int) -> None:
    _write_varint(salida, (numero << 3) | tipo_wire)


def _bytes_field(salida: bytearray, numero: int, cuerpo: bytes) -> None:
    _tag(salida, numero, _WIRE_BYTES)
    _write_varint(salida, len(cuerpo))
    salida.extend(cuerpo)


def _write_scalar(salida: bytearray, desc: Field, valor: Any) -> None:
    forma = SCALARS[desc.type]
    if forma == "bytes":
        _bytes_field(salida, desc.number, valor.encode("utf-8"))
    elif forma == "f64":
        _tag(salida, desc.number, _WIRE_F64)
        salida.extend(struct.pack("<d", float(valor)))
    elif forma == "f32":
        _tag(salida, desc.number, _WIRE_F32)
        salida.extend(struct.pack("<f", float(valor)))
    else:
        _tag(salida, desc.number, _WIRE_VARINT)
        _write_varint(salida, int(valor))


def _read_scalar(datos: bytes, pos: int, desc: Field, tipo_wire: int,
                 esq: Schema) -> tuple:
    if esq.kind_of(desc.type) == "enum":
        valor, pos = _read_varint(datos, pos)
        return valor, pos
    forma = SCALARS[desc.type]
    if forma == "bytes":
        largo, pos = _read_varint(datos, pos)
        return datos[pos:pos + largo].decode("utf-8"), pos + largo
    if forma == "f64":
        return struct.unpack_from("<d", datos, pos)[0], pos + 8
    if forma == "f32":
        return struct.unpack_from("<f", datos, pos)[0], pos + 4
    crudo, pos = _read_varint(datos, pos)
    if desc.type == "bool":
        return bool(crudo), pos
    if desc.type in ("int32", "int64"):
        return _signed(crudo), pos
    return crudo, pos


def _read_map_entry(datos: bytes, pos: int, fin: int, tipo: str,
                      esq: Schema) -> tuple:
    clave = ""
    valor = Message(tipo, esq, dueno=None)
    while pos < fin:
        etiqueta, pos = _read_varint(datos, pos)
        numero, tipo_wire = etiqueta >> 3, etiqueta & 7
        largo, pos = _read_varint(datos, pos)
        if numero == 1:
            clave = datos[pos:pos + largo].decode("utf-8")
        elif numero == 2:
            valor._read_fields(datos, pos, pos + largo)
        pos += largo
    return clave, valor


def _skip(datos: bytes, pos: int, tipo_wire: int) -> int:
    """Un campo que el esquema no conoce: se salta, no se inventa."""
    if tipo_wire == _WIRE_VARINT:
        _, pos = _read_varint(datos, pos)
        return pos
    if tipo_wire == _WIRE_F64:
        return pos + 8
    if tipo_wire == _WIRE_F32:
        return pos + 4
    if tipo_wire == _WIRE_BYTES:
        largo, pos = _read_varint(datos, pos)
        return pos + largo
    raise DecodeError(f"tipo de wire desconocido ({tipo_wire}) en {pos}")
