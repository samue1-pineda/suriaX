"""Los tipos de cable de protobuf y los varint."""

from __future__ import annotations


#: tipos de wire de protobuf que usa este esquema
_WIRE_VARINT = 0


_WIRE_F64 = 1


_WIRE_BYTES = 2


_WIRE_F32 = 5


_WIRE_DE = {"varint": _WIRE_VARINT, "f64": _WIRE_F64, "f32": _WIRE_F32,
            "bytes": _WIRE_BYTES}


class DecodeError(RuntimeError):
    """Bytes que no encajan con el esquema; el mensaje dice el offset."""


def _write_varint(salida: bytearray, valor: int) -> None:
    if valor < 0:
        # negativos de int32/int64: complemento a dos en 64 bits, no zigzag
        valor += 1 << 64
    while True:
        byte = valor & 0x7F
        valor >>= 7
        if valor:
            salida.append(byte | 0x80)
        else:
            salida.append(byte)
            return


def _read_varint(datos: bytes, pos: int) -> tuple:
    resultado = 0
    desplazamiento = 0
    while True:
        if pos >= len(datos):
            raise DecodeError(f"varint sin terminar en el offset {pos}")
        byte = datos[pos]
        pos += 1
        resultado |= (byte & 0x7F) << desplazamiento
        if not byte & 0x80:
            return resultado, pos
        desplazamiento += 7
        if desplazamiento > 63:
            raise DecodeError(f"varint de mas de 64 bits en el offset {pos}")


def _signed(valor: int) -> int:
    """Reinterpreta un varint de 64 bits como entero CON signo."""
    return valor - (1 << 64) if valor >= 1 << 63 else valor
