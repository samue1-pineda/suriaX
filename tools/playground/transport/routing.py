"""Qué ruta y qué método: GET, POST, OPTIONS y el 405."""

from __future__ import annotations

import mimetypes
import os
from capas import aplicacion, config
from capas.aplicacion import compile_source
from .settings import _JSON, _OPENAPI, _PAGE_CSP, _RUTAS, _STATIC


class RoutingMixin:
    __slots__ = ()

    def _route(self) -> str:
        return self.path.split("?", 1)[0]

    def _wrong_method(self, ruta: str) -> bool:
        """Responde 405 si la ruta es de la API y no admite este método."""
        permitido = _RUTAS.get(ruta)
        if permitido is None or permitido == self.command:
            return False
        self._problem(405, "método no permitido",
                       f"{ruta} solo admite {permitido}",
                       {"Allow": f"{permitido}, OPTIONS"})
        return True

    # -- rutas ----------------------------------------------------------- #
    def do_OPTIONS(self) -> None:  # noqa: N802 - lo impone BaseHTTPRequestHandler
        """La pregunta previa de un navegador que llama desde OTRO origen."""
        ruta = self._route()
        if ruta not in _RUTAS:
            self._problem(404, "no encontrado", "ruta desconocida")
            return
        cabeceras = {"Allow": f"{_RUTAS[ruta]}, OPTIONS"}
        if config.ORIGEN_PERMITIDO:
            cabeceras.update({
                "Access-Control-Allow-Origin": config.ORIGEN_PERMITIDO,
                "Access-Control-Allow-Methods": f"{_RUTAS[ruta]}, OPTIONS",
                "Access-Control-Allow-Headers": "Content-Type",
                "Access-Control-Max-Age": "600",
                "Vary": "Origin",
            })
        self._send(204, b"", "text/plain; charset=utf-8", cabeceras)

    def do_GET(self) -> None:  # noqa: N802
        ruta = self._route()
        if self._wrong_method(ruta):
            return
        if ruta == "/api/language":
            self._language()
            return
        if ruta == "/api/health":
            # 200 aunque un proveedor esté mal: lo que contesta es el
            # servidor, y está vivo. El estado de cada uno va en el cuerpo.
            self._json(200, aplicacion.health())
            return
        if ruta == "/api/openapi.json":
            with open(_OPENAPI, "rb") as fh:
                self._send(200, fh.read(), _JSON, self._api_headers())
            return
        if ruta == "/":
            ruta = "/index.html"
        # Solo se sirve lo que hay en 'static/': se resuelve la ruta real y se
        # comprueba que siga dentro. Sin esto, '../' saldría del directorio.
        destino = os.path.realpath(os.path.join(_STATIC, ruta.lstrip("/")))
        if not destino.startswith(os.path.realpath(_STATIC) + os.sep) \
                or not os.path.isfile(destino):
            self._send(404, b"no encontrado", "text/plain; charset=utf-8")
            return
        tipo = mimetypes.guess_type(destino)[0] or "application/octet-stream"
        # la página se revalida siempre: son cuatro archivos y una versión
        # vieja en caché habla con una API nueva.
        cabeceras = {"Cache-Control": "no-cache"}
        if tipo == "text/html":
            cabeceras["Content-Security-Policy"] = _PAGE_CSP
        with open(destino, "rb") as fh:
            self._send(200, fh.read(), f"{tipo}; charset=utf-8"
                       if tipo.startswith("text/") or "javascript" in tipo
                       else tipo, cabeceras)

    def do_POST(self) -> None:  # noqa: N802
        ruta = self._route()
        if ruta not in _RUTAS:
            self._problem(404, "no encontrado", "ruta desconocida")
            return
        if self._wrong_method(ruta):
            return
        leido = self._read_source()
        if leido is None:
            return
        source, debug = leido
        try:
            if ruta == "/api/lex":
                # solo el lexer: el editor lo pide en cada pausa al escribir y
                # correr el pipeline entero para colorear sería pagar cien
                # veces lo que cuesta la respuesta.
                self._json(200, aplicacion.lex_source(source))
                return
            self._json(200, compile_source(source, debug=debug))
        except Exception as exc:  # noqa: BLE001 - los proveedores ya no dejan
            # pasar sus fallos; lo que llega aquí es del propio servidor, y
            # tampoco puede tirarlo.
            self._problem(500, "fallo interno del servidor",
                           f"{type(exc).__name__}: {exc}")
