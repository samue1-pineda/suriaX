"""Pasar bloques de memoria a C++."""

from __future__ import annotations

import ctypes
from typing import Any, Dict, Optional, Tuple


#: Elemento de un bloque -> tipo de ctypes del buffer que cruza. Un bloque de
#: structs o de cadenas no es un buffer, es un grafo de objetos.
_BUFFER: Dict[type, Any] = {int: ctypes.c_int64, float: ctypes.c_double}


def _to_buffer(bloque: Any) -> Tuple[Any, Any, Optional[str]]:
    """Un ``Block`` -> ``(buffer de ctypes, tipo del elemento, motivo si no cruza)``.

    Es copia de entrada y salida, no memoria compartida.
    """
    valores = []
    for celda in bloque.cells:
        valor = celda.value
        if valor is None:
            valor = 0
        valores.append(valor)
    tipos = {type(v) for v in valores if not isinstance(v, bool)}
    if not tipos:
        elemento = ctypes.c_int64
    elif len(tipos) > 1:
        return None, None, ("el bloque mezcla tipos y no es un buffer de "
                            "maquina")
    else:
        elemento = _BUFFER.get(tipos.pop())
        if elemento is None:
            return None, None, ("sus elementos no tienen representacion de "
                                "maquina (solo 'int', 'float' y 'byte' cruzan "
                                "como buffer)")
    arreglo = (elemento * len(valores))(*valores)
    return arreglo, elemento, None
