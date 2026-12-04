"""La frontera de tipos: de un tipo de suriaX a uno de ctypes."""

from __future__ import annotations

import ctypes
from typing import Any, Dict, Optional, Tuple


#: Tipo del lenguaje -> tipo de ``ctypes`` en la frontera. Tiene que decir lo
#: mismo que ``compiler/suriax_htims/utils/cxx.py`` (el otro lado del
#: contrato); un test compara las dos.
_CTYPES: Dict[int, Any] = {}


def _tabla() -> Dict[int, Any]:
    """La tabla ``TypeKind -> ctypes``, construida al primer uso para no exigir protobuf al importar."""
    if _CTYPES:
        return _CTYPES
    # espejo de 'TypeKind' del .proto (valores estables)
    _CTYPES.update({
        1: None,                   # VOID
        2: ctypes.c_bool,          # BOOL
        3: ctypes.c_int64,         # INT
        4: ctypes.c_double,        # FLOAT
        5: ctypes.c_uint32,        # CHAR: un code point
        6: ctypes.c_char_p,        # STR: 'const char*' UTF-8
        7: ctypes.c_void_p,        # POINTER
        12: ctypes.c_uint8,        # BYTE
    })
    return _CTYPES


#: Un ``byte ptr`` cruza como buffer de ``uint8_t``. Lo decide el TIPO del
#: parámetro: las celdas (enteros de Python) no dicen si el bloque es de bytes.
_PTR_BYTE = ctypes.POINTER(ctypes.c_uint8)


#: ``TypeKind`` que NO se pueden pasar por esta frontera, con el porqué.
_NO_ABI = {
    8: "un nullable: cómo viaja el nulo a C++ todavía no está fijado",
    9: "un tipo nominal: su layout en C++ lo decidirá el backend nativo",
    10: "un 'type' de primera clase",
    11: "un 'error T': el acarreo del error a C++ no está fijado",
}


def _ctypes_type(unidad, type_id: int) -> Tuple[Any, Optional[str]]:
    """``type_id`` -> tipo de ctypes, o ``(None, motivo)`` si no cruza."""
    tipos = unidad.module.types
    if type_id >= len(tipos):
        return None, "tipo desconocido"
    kind = tipos[type_id].kind
    motivo = _NO_ABI.get(kind)
    if motivo is not None:
        return None, motivo
    if kind == 7 and tipos[type_id].inner.kind == 12:   # 'byte ptr'
        return _PTR_BYTE, None
    tabla = _tabla()
    if kind not in tabla:
        return None, f"tipo sin equivalente en C ({kind})"
    return tabla[kind], None
