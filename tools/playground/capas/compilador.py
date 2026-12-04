"""Adaptador del compilador: el frontend, importado como librería.

Lo llama de uno en uno (el frontend guarda estado global) y convierte
cualquier excepción en el estado ``error_interno``.
"""

from __future__ import annotations

import os
import sys
import threading
import traceback

from . import config
from .estados import (ERROR_DEL_PROGRAMA, ERROR_INTERNO, NO_DISPONIBLE, OK,
                      proveedor, sin_rutas)

for _p in (config.REPO, os.path.join(config.REPO, "compiler")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

#: las fases que entrega el frontend, en orden. Cuando el compilador falla por
#: dentro, la respuesta las trae todas igual, cada una con su motivo: un panel
#: que falta se confunde con una pestaña que no existe.
FASES = ("tokens", "ast", "typed_ast", "symbols", "hir", "link")

#: severidades que detienen la compilación (las de ``error_handler``).
_DETIENEN = ("critical", "panic")

_CANDADO = threading.Lock()

_ARCHIVO = "playground.srcx"


def _recolectar(fuente: str) -> dict:
    from compiler.driver.artifacts import collect
    return collect(fuente, path=_ARCHIVO)


def _solo_lexico(fuente: str) -> dict:
    from compiler.driver.artifacts import lex_only
    return lex_only(fuente, path=_ARCHIVO)


def _anotar(exc: BaseException) -> str:
    """Deja la traza en el registro del servidor y devuelve lo publicable
    (tipo y mensaje: la traza lleva rutas de la máquina)."""
    traceback.print_exception(type(exc), exc, exc.__traceback__,
                              file=sys.stderr)
    return f"{type(exc).__name__}: {exc}"


def compilar(fuente: str) -> tuple:
    """Todas las fases del frontend. Devuelve ``(payload, proveedor)``.

    El ``payload`` es el de ``driver.artifacts.collect``; cuando el compilador
    falla por dentro es uno vacío con la misma forma.
    """
    try:
        with _CANDADO:
            payload = _recolectar(fuente)
    except Exception as exc:  # noqa: BLE001 - el fallo es un dato, no un 500
        detalle = _anotar(exc)
        motivo = f"el compilador falló por dentro ({detalle})"
        return ({"source": fuente, "path": _ARCHIVO, "diagnostics": [],
                 "phases": {fase: {"ok": False, "status": ERROR_INTERNO,
                                   "reason": motivo} for fase in FASES}},
                proveedor(ERROR_INTERNO, detalle))

    # el compilador nombra rutas de ESTA máquina en algunos mensajes ("rutas
    # probadas: ..."): no se publican.
    for diag in payload["diagnostics"]:
        diag["message"] = sin_rutas(diag["message"])

    if "phir" in payload:
        propio = proveedor(OK)
    elif any(d.get("severity") in _DETIENEN for d in payload["diagnostics"]):
        propio = proveedor(ERROR_DEL_PROGRAMA)
    else:
        # sin HIR y sin un error del programa: al entorno le falta algo
        propio = proveedor(NO_DISPONIBLE,
                           payload["phases"].get("hir", {}).get("reason", ""))
    # la fase que no se produjo lleva el mismo estado que el compilador.
    for fase in payload["phases"].values():
        fase["status"] = OK if fase.get("ok") else propio["status"]
    return payload, propio


def lexico(fuente: str) -> tuple:
    """Solo el análisis léxico. Devuelve ``(payload, proveedor)``."""
    try:
        with _CANDADO:
            return _solo_lexico(fuente), proveedor(OK)
    except Exception as exc:  # noqa: BLE001
        return ({"tokens": [], "diagnostics": []},
                proveedor(ERROR_INTERNO, _anotar(exc)))


def salud() -> dict:
    """¿Puede compilar este entorno? No compila nada: mira que esté todo."""
    try:
        from compiler.driver import artifacts  # noqa: F401
    except Exception as exc:  # noqa: BLE001
        return proveedor(ERROR_INTERNO, _anotar(exc))
    try:
        from compiler.hir.stubs import load_hir_pb2
        load_hir_pb2()
    except Exception as exc:  # noqa: BLE001 - protobuf no instalado
        return proveedor(NO_DISPONIBLE,
                         f"la fase HIR necesita protobuf: {exc}")
    return proveedor(OK)
