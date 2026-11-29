"""Leer y escribir mensajes DAP (cabecera Content-Length + JSON)."""

from __future__ import annotations

import json
from typing import Optional


class TransportMixin:
    __slots__ = ()

    # ------------------------------------------------------------------ #
    # el cable
    # ------------------------------------------------------------------ #
    def _read_message(self) -> Optional[dict]:
        largo = None
        while True:
            linea = self._entrada.readline()
            if not linea:
                return None
            linea = linea.strip()
            if not linea:
                break
            nombre, _, valor = linea.partition(b":")
            if nombre.strip().lower() == b"content-length":
                largo = int(valor.strip())
        if largo is None:
            return None
        cuerpo = self._entrada.read(largo)
        if len(cuerpo) < largo:
            return None
        return json.loads(cuerpo.decode("utf-8"))

    def _send(self, mensaje: dict) -> None:
        with self._escribe:
            self._seq += 1
            mensaje["seq"] = self._seq
            cuerpo = json.dumps(mensaje, ensure_ascii=False).encode("utf-8")
            self._salida.write(b"Content-Length: %d\r\n\r\n" % len(cuerpo))
            self._salida.write(cuerpo)
            self._salida.flush()

    def evento(self, nombre: str, cuerpo: Optional[dict] = None) -> None:
        self._send({"type": "event", "event": nombre, "body": cuerpo or {}})

    def _respond(self, peticion: dict, cuerpo: Optional[dict] = None, *,
                  error: str = "") -> None:
        respuesta = {"type": "response", "request_seq": peticion["seq"],
                     "command": peticion["command"], "success": not error}
        if error:
            respuesta["message"] = error
        else:
            respuesta["body"] = cuerpo or {}
        self._send(respuesta)
