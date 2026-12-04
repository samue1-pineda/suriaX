"""El manejador HTTP: una petición, y los mixins que la atienden."""

from __future__ import annotations

import sys
from capas import config
from http.server import BaseHTTPRequestHandler
from .responses import ResponsesMixin
from .routing import RoutingMixin
from .endpoints import EndpointsMixin


class Handler(ResponsesMixin, RoutingMixin, EndpointsMixin, BaseHTTPRequestHandler):
    server_version = "suriaX-playground"

    #: no se anuncia la versión de Python: no le sirve a nadie que no esté
    #: buscando qué fallo conocido probar.
    sys_version = ""

    def setup(self) -> None:
        # segundos sin recibir nada antes de soltar la conexión: sin cota,
        # un cliente que no envía ocupa un hilo para siempre.
        self.timeout = config.ESPERA_CLIENTE
        super().setup()

    def log_message(self, fmt, *args):  # noqa: D102 - una línea por petición
        sys.stderr.write(f"{self.address_string()} {fmt % args}\n")
