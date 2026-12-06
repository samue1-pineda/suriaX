"""Lanzar otro programa."""

from __future__ import annotations

from typing import Any, Dict
from ..errors import FileAccessError
from ..memory.block import Block


_LAST_RUN: Dict[str, str] = {"salida": "", "errores": ""}


def _run_command(argumentos: Any, n: Any, entrada: Any) -> int:
    """Ejecuta ``argumentos[:n]`` sin shell: el primero es el programa y los demás llegan tal cual."""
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
    # la salida del otro programa puede no ser UTF-8
    _LAST_RUN["salida"] = hecho.stdout.decode("utf-8", errors="replace")
    _LAST_RUN["errores"] = hecho.stderr.decode("utf-8", errors="replace")
    return hecho.returncode
