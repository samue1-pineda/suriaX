#!/usr/bin/env python3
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

La lógica del transporte vive en el paquete hermano ``transport/`` (ajustes,
respuestas, rutas, endpoints, ``--check``). Este archivo es solo la entrada:
el comando de despliegue y ``import server`` no cambian.
"""

from __future__ import annotations

import os
import sys

_HERE = os.path.abspath(os.path.dirname(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from capas.aplicacion import compile_source  # noqa: E402,F401 - API pública
from capas.config import cargar_env  # noqa: E402,F401 - API pública
from transport import (MAX_SOURCE_BYTES, Handler, _RUTAS,  # noqa: E402,F401
                       comprobar, main)

if __name__ == "__main__":
    raise SystemExit(main())
