"""El pipeline de compilación, sin terminal: :func:`compile_source` -> ``CompileResult``.

Solo compila: lo que cuenta sale por el ``Reporter`` del llamador y
ejecutar es de :mod:`compiler.driver.execute`.

====================  ======================================================
``entry``             :func:`compile_source`: la entrada y el ICE000
``compilation``       :class:`Compilation`: el estado y el orden de las fases
``stages/``           una etapa por archivo (ver su ``__init__``)
``library_units``     compilar y volcar las unidades ``.libsrx`` importadas
``diagnostics``       encabezado y publicación de un lote de diagnósticos
``control``           fase en curso, salida temprana, cronometraje
``tooling_bridge``    el único cruce hacia ``compiler.config``
====================  ======================================================
"""

from __future__ import annotations

from .compilation import Compilation
from .entry import compile_source
from .library_units import build_library_units, emit_library_units
from .tooling_bridge import load_config

__all__ = ["load_config", "compile_source", "emit_library_units"]
