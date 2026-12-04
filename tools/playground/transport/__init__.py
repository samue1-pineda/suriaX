"""Servidor del playground: el compilador de verdad detrás de una página.

Existe porque el compilador ya sabe entregar cada fase (``driver/artifacts``)
y no había forma de VERLAS sin una terminal. La alternativa era reimplementar
el frontend en TypeScript para que corriera en el navegador; sería un segundo
compilador que mantener sincronizado con este, y el proyecto ya sabe lo que
cuesta tener dos respuestas para la misma pregunta.

Sin dependencias: ``http.server`` de la biblioteca estándar. Este archivo es
solo la capa de TRANSPORTE —rutas, cabeceras, límites y errores HTTP—; lo que
se compila y con quién está en ``capas/`` (ver su docstring).

    python tools/playground/server.py            # http://127.0.0.1:8000
    PORT=3000 python tools/playground/server.py
    HOST=0.0.0.0 python tools/playground/server.py   # publicado en la red

En una plataforma el puerto lo pone ella en ``PORT``; el volcado del backend
web va a ``.web/``, que es su carpeta de artefactos generados.
"""

# Este paquete reemplaza al modulo transport.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .settings import _HERE, MAX_SOURCE_BYTES, _STATIC, _RUTAS, _OPENAPI, _MAX_DISCARD, _PAGE_CSP, _JSON, _PROBLEM_JSON
from .handler import Handler
from .check import comprobar
from .entry import main
