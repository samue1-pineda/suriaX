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
        if not value.fields:
            return value.variant
        dentro = ", ".join(format_value(c.value) for c in value.fields)
        return f"{value.variant}({dentro})"
    return str(value)
