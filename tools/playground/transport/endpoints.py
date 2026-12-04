"""Lo que hace cada ruta de la API: el contrato del lenguaje y leer el fuente (con su límite)."""

from __future__ import annotations

import json

from .settings import MAX_SOURCE_BYTES, _MAX_DISCARD

#: el contrato del lenguaje se construye UNA vez por proceso: no cambia en
#: caliente y recorrer toda la taxonomía de errores en cada petición sería
#: trabajo repetido para dar siempre lo mismo.
#: Vive en ESTE archivo porque es el que la escribe (``global``).
_LANGUAGE = None


class EndpointsMixin:
    __slots__ = ()

    def _language(self) -> None:
        """El contrato del lenguaje: categorías de token y catálogo de errores.

        La página NO clasifica tokens ni explica códigos por su cuenta: los
        pide. ``lang_info`` existe justo para eso ("para que la extensión
        coloree sin reimplementar la gramática") y un segundo consumidor con
        sus propias reglas volvería a inventar la respuesta — que es como el
        playground acabó decidiendo por regex si ``INT`` era un tipo.
        """
        global _LANGUAGE
        try:
            if _LANGUAGE is None:
                from suriax_ast.lang_info import build_language_info
                _LANGUAGE = build_language_info()
        except Exception as exc:  # noqa: BLE001
            self._problem(500, "fallo interno del compilador",
                           f"{type(exc).__name__}: {exc}")
            return
        self._json(200, _LANGUAGE)

    def _discard_body(self, largo: int) -> None:
        """Lee y tira un cuerpo que no se va a usar, hasta una cota.

        Responder sin leerlo corta la conexión mientras el cliente todavía
        envía, y lo que ve no es el 413 sino una conexión abortada. Pasada la
        cota no se lee más: se responde y se cierra.
        """
        self.close_connection = True
        resto = min(largo, _MAX_DISCARD)
        try:
            while resto > 0:
                trozo = self.rfile.read(min(resto, 64 * 1024))
                if not trozo:
                    return
                resto -= len(trozo)
        except OSError:
            return

    def _read_source(self) -> tuple | None:
        """Lee ``(source, debug)`` del cuerpo, o responde el error y da None."""
        tipo = (self.headers.get("Content-Type") or "").split(";", 1)[0]
        if tipo.strip().lower() != "application/json":
            # además de ser lo correcto, obliga al navegador a preguntar
            # antes (CORS): una página ajena no puede poner a compilar a un
            # servidor local con un formulario.
            self._problem(415, "tipo de contenido no admitido",
                           "el cuerpo debe ser application/json")
            return None
        try:
            largo = int(self.headers.get("Content-Length") or "")
        except ValueError:
            self._problem(411, "falta la longitud",
                           "la petición debe traer Content-Length")
            return None
        if largo < 0:
            self._problem(400, "petición ilegible", "Content-Length negativo")
            return None
        if largo > MAX_SOURCE_BYTES:
            self._discard_body(largo)
            self._problem(413, "fuente demasiado grande",
                           f"el fuente no puede pasar de "
                           f"{MAX_SOURCE_BYTES // 1024} KB")
            return None
        try:
            cuerpo = json.loads(self.rfile.read(largo) or b"{}")
        except (ValueError, UnicodeDecodeError) as exc:
            self._problem(400, "petición ilegible", f"petición ilegible: {exc}")
            return None
        except OSError:
            # el cliente dejó de enviar: no hay a quién responderle.
            self.close_connection = True
            return None
        if not isinstance(cuerpo, dict) \
                or not isinstance(cuerpo.get("source", ""), str):
            self._problem(400, "petición ilegible",
                           'se espera un objeto con "source" de tipo texto')
            return None
        return cuerpo.get("source", ""), bool(cuerpo.get("debug", False))
