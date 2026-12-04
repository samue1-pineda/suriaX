"""La entrada estándar del programa."""

from __future__ import annotations

import sys
from typing import Any, Dict
from ..errors import FileAccessError


# --- stdlib/sistema/entrada: la entrada estándar ------------------------------- #
# Se lee como BYTES y se decodifica como UTF-8 aquí, no con la codificación
# de la consola: la misma regla que un archivo, en cualquier máquina. Un fin
# de línea '\r\n' o '\n' no forma parte de la línea.
#
# El flujo se puede CAMBIAR (``fijar_entrada``): bajo el depurador la entrada
# estándar del proceso es el canal del protocolo, y si el programa la leyera
# se comería los mensajes del editor.

_STDIN: Dict[str, Any] = {"flujo": None, "pendiente": None, "fin": False}


def fijar_entrada(flujo: Any) -> None:
    """Lo que el programa leerá como entrada estándar: un flujo binario
    (``io.BytesIO(b"")`` = una entrada vacía). ``None`` = la del proceso."""
    _STDIN.update(flujo=flujo, pendiente=None, fin=False)


def _stdin_stream() -> Any:
    flujo = _STDIN["flujo"]
    return flujo if flujo is not None else sys.stdin.buffer


def _decode(datos: bytes) -> str:
    try:
        return datos.decode("utf-8")
    except UnicodeDecodeError:
        raise FileAccessError("la entrada estándar no es texto UTF-8") from None


def _peek_line() -> None:
    """Deja la siguiente línea en ``pendiente`` (o marca el fin): saber si
    queda algo exige intentar leerlo."""
    if _STDIN["pendiente"] is not None or _STDIN["fin"]:
        return
    crudo = _stdin_stream().readline()
    if not crudo:
        _STDIN["fin"] = True
        return
    _STDIN["pendiente"] = crudo


def _stdin_done() -> bool:
    _peek_line()
    return _STDIN["pendiente"] is None


def _read_line() -> str:
    _peek_line()
    crudo = _STDIN["pendiente"]
    if crudo is None:
        raise FileAccessError(
            "la entrada estándar se terminó: pregunta antes con 'terminada()'")
    _STDIN["pendiente"] = None
    if crudo.endswith(b"\n"):
        crudo = crudo[:-1]
        if crudo.endswith(b"\r"):
            crudo = crudo[:-1]
    return _decode(crudo)


def _read_all_stdin() -> str:
    """Todo lo que queda, tal cual (los fines de línea incluidos)."""
    previo = _STDIN["pendiente"] or b""
    _STDIN["pendiente"] = None
    resto = b"" if _STDIN["fin"] else _stdin_stream().read()
    _STDIN["fin"] = True
    return _decode(previo + resto)
