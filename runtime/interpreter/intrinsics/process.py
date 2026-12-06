"""Argumentos del programa, salir y la salida de errores."""

from __future__ import annotations

import os
import sys
from typing import Any, List
from ..errors import IndexOutOfRangeError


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
    """Termina el programa ya, sin desenrollar ni correr ningún ``__free__`` (como ``std::_Exit``).

    Lo ya escrito se vuelca antes de salir.
    """
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(int(codigo))


def _write_stderr(texto: Any) -> None:
    sys.stderr.write(str(texto))
