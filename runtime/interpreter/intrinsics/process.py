"""Argumentos del programa, salir y la salida de errores."""

from __future__ import annotations

import os
import sys
from typing import Any, List
from ..errors import IndexOutOfRangeError


# --------------------------------------------------------------------------- #
# llamadas al HOST: archivos, argumentos y salida (stdlib/sistema.libsrx)
# --------------------------------------------------------------------------- #
#
# No son syscalls: son servicios del host con el MISMO contrato en el
# intérprete y en la VM ('backend/src/vm/host.cpp', 'Machine::host_call'). Un programa
# no puede notar en qué motor corre, así que:
#   - los mensajes de error son canónicos (ver FileAccessError);
#   - los archivos se leen y escriben como UTF-8 SIN traducir los fines de
#     línea (newline=""): '\r\n' llega como '\r\n' en los dos motores;
#   - una carpeta se lista ORDENADA por nombre: el orden del sistema de
#     archivos no está definido y cambia entre máquinas.

#: los argumentos del programa: [archivo que se ejecuta, *los de después de --]
_ARGUMENTS: List[str] = []


def fijar_argumentos(argumentos: List[str]) -> None:
    """Los argumentos que verá el programa (los pone el CLI)."""
    _ARGUMENTS[:] = [str(a) for a in argumentos]


def _argument_count() -> int:
    return len(_ARGUMENTS)


def _argument_at(i: Any) -> str:
    if not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < len(_ARGUMENTS):
        raise IndexOutOfRangeError(
            f"argumento {i} fuera de rango [0, {len(_ARGUMENTS)})")
    return _ARGUMENTS[i]


def _exit_now(codigo: Any) -> None:
    """Termina el programa AHORA, sin desenrollar: no corren los '__free__'
    pendientes, ni los de los locales ni los de las globales (como
    'std::_Exit' en C++ u 'os._exit' en Python; 'std::exit' sí destruiría
    los estáticos). Lo que ya se escribió se vuelca antes de salir."""
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(int(codigo))


def _write_stderr(texto: Any) -> None:
    sys.stderr.write(str(texto))
