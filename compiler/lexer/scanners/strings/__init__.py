"""Scanners de literales de cadena (``"..."``, ``f"..."``) y de carácter (``'x'``).

Las dos formas de cadena dan ``STRING_LIT`` con un ``StringValue``; las fases
siguientes distinguen por ``StringValue.is_interpolated``. Errores: sin
cerrar ``LEX003``, escape desconocido ``LEX005``, carácter que no es un solo
code point ``LEX012``, interpolación mal formada ``LEX002``.
"""

from __future__ import annotations

from .escapes import _ESCAPES, _string_end, _char_end
from .interpolation import _opens_fstring, find_interpolation_end, join_adjacent
from .quoted import scan_string, scan_fstring, _scan_quoted
from .char import scan_char
