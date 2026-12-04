"""El pipeline de compilación, sin terminal.

Es el antiguo ``compiler/main.py::_run_source``, que hacía cinco cosas a la vez:
cargar la configuración, compilar, escribir artefactos, imprimir el progreso,
ejecutar el programa y decidir el código de salida. Todo junto significaba
que la única manera de compilar era pasando por el ``argparse``, y que
``suri run`` (suriniX) habría tenido que reimplementarlo o invocar al
proceso.

Aquí queda **solo compilar**. Lo que se contaba por ``print`` sale ahora por
el :class:`~driver.reporting.Reporter` que pase el llamador, lo que se
devolvía como un ``int`` es un :class:`~driver.options.CompileResult`, y
EJECUTAR es de :mod:`driver.execute`: el pipeline deja el ``.phir`` y dice si
el target lo pide, pero no lo lanza.

Paquete (un archivo, una responsabilidad):

====================  ======================================================
``entry``             :func:`compile_source`: la entrada y el ICE000
``compilation``       :class:`Compilation`: el estado y el ORDEN de las fases
``stages/``           una etapa por archivo (ver su ``__init__``)
``library_units``     compilar y volcar las unidades ``.libsrx`` importadas
``diagnostics``       encabezado y publicación de un lote de diagnósticos
``control``           fase en curso, salida temprana, cronometraje
``tooling_bridge``    el ÚNICO cruce hacia ``config/`` (la frontera)
====================  ======================================================
"""

from __future__ import annotations

from .compilation import Compilation
from .entry import compile_source
from .library_units import build_library_units, emit_library_units
from .tooling_bridge import load_config

__all__ = ["load_config", "compile_source", "emit_library_units"]
