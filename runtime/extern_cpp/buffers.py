"""Pasar bloques de memoria a C++."""

from __future__ import annotations

import ctypes
from typing import Any, Dict, Optional, Tuple


#: Elemento de un bloque -> tipo de ctypes del buffer que cruza.
#: Solo los que tienen una representación de máquina evidente: un bloque de
#: structs o de cadenas no es un buffer, es un grafo de objetos.
_BUFFER: Dict[type, Any] = {int: ctypes.c_int64, float: ctypes.c_double}


def _to_buffer(bloque: Any) -> Tuple[Any, Any, Optional[str]]:
    """Un ``Block`` del intérprete -> un buffer contiguo de ctypes.

    Aquí está la diferencia entre "invocable" y COMBINABLE. La memoria del
    intérprete no son bytes: es una lista de celdas de Python, cada una con
    su estado (viva, movida, liberada) — que es lo que hace cumplir el
    modelo de propiedad. C++ no puede leer eso, así que se copia a un buffer
    de verdad, se pasa el puntero, y al volver se copia de vuelta si el
    puntero era mutable.

    Es COPIA DE ENTRADA Y SALIDA, no memoria compartida, y la diferencia se
    nota: C++ no ve los cambios que suriaX haga DURANTE la llamada (no puede
    haberlos, es de un solo hilo) y suriaX ve los de C++ solo al volver. El
    backend nativo pasará el puntero real —su memoria sí son bytes— y esta
    copia desaparecerá; el contrato que ve el usuario no cambia.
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
