#!/usr/bin/env python3
"""Servidor del playground: el compilador de verdad detrás de una página.

Este archivo es solo la entrada (el comando de despliegue y ``import
server``); el transporte vive en ``transport/`` y lo que se compila, en
``capas/``.

    python tools/playground/server.py            # http://127.0.0.1:8000
    PORT=3000 python tools/playground/server.py
    HOST=0.0.0.0 python tools/playground/server.py   # publicado en la red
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
