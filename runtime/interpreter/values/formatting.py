"""Cómo se escribe un valor (repr del intérprete)."""

from __future__ import annotations

from typing import Any
from .enums import EnumValue


def format_value(value: Any) -> str:
    """Representación para f-strings y trazas (estable, educativa)."""
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, EnumValue):
        # 'Literal(5)' — la misma forma con la que se escribe en el fuente.
        if not value.fields:
            return value.variant
        dentro = ", ".join(format_value(c.value) for c in value.fields)
        return f"{value.variant}({dentro})"
    return str(value)


# Nombres que archivos anteriores de este paquete usan al ejecutar y que
# no podían importar al cargar sin formar un ciclo: se los da este archivo.
from . import structs as _structs_module  # noqa: E402
_structs_module.format_value = format_value
