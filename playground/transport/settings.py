"""Los límites y contratos del transporte: rutas, tamaños, CSP, tipos de contenido."""

from __future__ import annotations

import os
from capas import config


_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


MAX_SOURCE_BYTES = config.MAX_FUENTE


_STATIC = config.ESTATICOS



#: las rutas de la API y el método que acepta cada una. Lo que no está aquí
#: y no es un archivo de 'static/' no existe.
_RUTAS = {
    "/api/compile": "POST",
    "/api/lex": "POST",
    "/api/language": "GET",
    "/api/health": "GET",
    "/api/openapi.json": "GET",
}


#: la descripción de la API (OpenAPI 3.1). Se sirve tal cual está en disco.
_OPENAPI = os.path.join(_HERE, "openapi.json")


#: lo más que se lee de un cuerpo rechazado por grande antes de responder.
_MAX_DISCARD = 8 * config.MAX_FUENTE


#: De dónde puede cargar cosas la página. Todo de este servidor, con dos
#: excepciones que se nombran:
#:   - los scripts de ``cdn.jsdelivr.net``: de ahí sale Mermaid (el diagrama
#:     de la pestaña Símbolos), con la versión fija en ``static/app.js``;
#:   - los estilos en línea: Mermaid los escribe dentro del SVG que genera.
#: Lo demás —otros orígenes, ``eval``, formularios hacia fuera, cambiar la
#: base de las rutas— queda cerrado.
_PAGE_CSP = "; ".join((
    "default-src 'none'",
    "script-src 'self' https://cdn.jsdelivr.net",
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data:",
    "font-src 'self' data:",
    "connect-src 'self'",
    "base-uri 'none'",
    "form-action 'none'",
))


_JSON = "application/json; charset=utf-8"


#: RFC 9457: el formato de un error HTTP que una herramienta puede leer.
_PROBLEM_JSON = "application/problem+json; charset=utf-8"
