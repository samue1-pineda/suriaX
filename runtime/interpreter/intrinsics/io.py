"""Escribir en la salida estándar."""

from __future__ import annotations

import sys
from typing import Any


def _suriax_write(s: Any) -> None:
    sys.stdout.write(str(s))
