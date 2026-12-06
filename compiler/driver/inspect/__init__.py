"""Canales de consulta para editores y visualizadores; ninguno produce un ``.phir``.

``emit_stage`` vuelca una fase (como ``#test <fase>``), ``emit_diagnostics``
devuelve todos los diagnósticos de un buffer, ``emit_index`` añade el
índice de símbolos y ``emit_extensions`` las extensiones del proyecto.
"""

from __future__ import annotations

from .extensions import emit_extensions
from .stage import emit_stage
from .extents import _token_extents, _with_extent, _with_file
from .index import emit_index
from .diagnostics import emit_diagnostics

__all__ = ["emit_stage", "emit_diagnostics", "emit_index", "emit_extensions"]
