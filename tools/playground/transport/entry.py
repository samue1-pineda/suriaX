"""Levantar el servidor (o comprobar el entorno)."""

from __future__ import annotations

import sys
from capas import config
from http.server import ThreadingHTTPServer
from .check import comprobar
from .handler import Handler


def main(argv: list | None = None) -> int:
    argumentos = sys.argv[1:] if argv is None else argv
    if argumentos == ["--check"]:
        return comprobar()
    if argumentos:
        print("uso: python tools/playground/server.py [--check]", file=sys.stderr)
        print("la configuración va por variables de entorno "
              "(ver tools/playground/README.md)", file=sys.stderr)
        return 2
    servidor = ThreadingHTTPServer((config.HOST, config.PUERTO), Handler)
    servidor.daemon_threads = True
    donde = "localhost" if config.HOST == "127.0.0.1" else config.HOST
    print(f"suriaX playground en http://{donde}:{servidor.server_address[1]}",
          file=sys.stderr)
    if config.HOST == "127.0.0.1":
        print("  (solo esta máquina; HOST=0.0.0.0 lo publica en la red)",
              file=sys.stderr)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nadiós", file=sys.stderr)
    return 0
