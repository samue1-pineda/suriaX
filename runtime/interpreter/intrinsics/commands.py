"""Lanzar otro programa."""

from __future__ import annotations

from typing import Any, Dict
from ..errors import FileAccessError
from ..memory.block import Block


# --- stdlib/sistema/comandos: lanzar otro programa ----------------------------- #
# Sin intérprete de órdenes de por medio: el primer argumento es el programa
# y los demás le llegan tal cual, sin comillas ni expansiones. Así un nombre
# de archivo con espacios o con ';' no se convierte en otra orden.

_LAST_RUN: Dict[str, str] = {"salida": "", "errores": ""}


def _run_command(argumentos: Any, n: Any, entrada: Any) -> int:
    import subprocess

    if not isinstance(argumentos, Block) or not 0 < n <= len(argumentos):
        raise FileAccessError("no hay programa que ejecutar")
    orden = [str(c.value) for c in argumentos.cells[:n]]
    try:
        hecho = subprocess.run(orden, input=str(entrada).encode("utf-8"),
                               capture_output=True)
    except FileNotFoundError:
        raise FileAccessError(f"no existe el programa '{orden[0]}'") from None
    except OSError:
        raise FileAccessError(f"no se pudo ejecutar '{orden[0]}'") from None
    # lo que escribió el otro programa no tiene por qué ser UTF-8: lo que no
    # lo sea llega como U+FFFD en vez de impedir leer el resto.
    _LAST_RUN["salida"] = hecho.stdout.decode("utf-8", errors="replace")
    _LAST_RUN["errores"] = hecho.stderr.decode("utf-8", errors="replace")
    return hecho.returncode
