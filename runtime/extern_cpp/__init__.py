"""``#extern cpp`` en el intérprete: compila los bloques del programa y liga sus prototipos.

API: :func:`bind` y :class:`Report`. El lado C++ exporta con ``extern "C"``;
solo se ligan los prototipos que el programa declara.
"""

from __future__ import annotations

from .toolchain import _cpp_standard, FLAGS_ENV, _compilador, _banderas
from .abi import _CTYPES, _tabla, _PTR_BYTE, _NO_ABI, _ctypes_type
from .sources import _blocks, _requirements, _prototypes, _fuente, _target_path, _settings
from .build import _MODULE_PREFIX, definidos_coff, _build
from .buffers import _BUFFER, _to_buffer
from .binding import Report, _wrap, bind

__all__ = ["Report", "bind"]
