"""Capa de transporte del playground: rutas, cabeceras, límites y errores HTTP.

Cada responsabilidad vive en su archivo y aquí se reexporta todo.
"""

from __future__ import annotations

from .settings import _HERE, MAX_SOURCE_BYTES, _STATIC, _RUTAS, _OPENAPI, _MAX_DISCARD, _PAGE_CSP, _JSON, _PROBLEM_JSON
from .handler import Handler
from .check import comprobar
from .entry import main
