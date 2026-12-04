"""Cómo sale una respuesta: cuerpo, cabeceras de la API, JSON y errores RFC 9457."""

from __future__ import annotations

import json
from capas import config
from .settings import _JSON, _PROBLEM_JSON


class ResponsesMixin:
    __slots__ = ()

    # -- respuestas ------------------------------------------------------ #
    def _send(self, status: int, body: bytes, content_type: str,
              extra: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        # el navegador NO adivina el tipo de lo que se le sirve, y la página
        # no le cuenta a otros sitios desde dónde se llegó.
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for clave, valor in (extra or {}).items():
            self.send_header(clave, valor)
        self.end_headers()
        self.wfile.write(body)

    def _api_headers(self) -> dict:
        # una respuesta de la API son datos: no se guarda y, si alguien la
        # abre como página, no puede cargar ni ejecutar nada.
        cabeceras = {"Cache-Control": "no-store",
                     "Content-Security-Policy": "default-src 'none'"}
        if config.ORIGEN_PERMITIDO:
            cabeceras["Access-Control-Allow-Origin"] = config.ORIGEN_PERMITIDO
            cabeceras["Vary"] = "Origin"
        return cabeceras

    def _json(self, status: int, payload: dict) -> None:
        self._send(status, json.dumps(payload, ensure_ascii=False).encode(),
                   _JSON, self._api_headers())

    def _problem(self, status: int, titulo: str, detalle: str,
                  extra: dict | None = None) -> None:
        """Un error HTTP: la petición no se pudo atender.

        No es lo mismo que un programa que no compila —eso es una respuesta
        200 con sus diagnósticos—. ``error`` repite el detalle para quien ya
        leía ese campo antes de que el formato fuese el de la RFC 9457.
        """
        cuerpo = {"type": "about:blank", "title": titulo, "status": status,
                  "detail": detalle, "error": detalle}
        self._send(status, json.dumps(cuerpo, ensure_ascii=False).encode(),
                   _PROBLEM_JSON, {**self._api_headers(), **(extra or {})})
