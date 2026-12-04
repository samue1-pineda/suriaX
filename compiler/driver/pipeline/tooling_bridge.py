"""El ÚNICO cruce del driver hacia el tooling (``config/``).

El compilador no debería conocer a suriniX (ver ``ARCHITECTURE.md``, *La
frontera*, y ``test/unit/test_frontera_tooling.py``), pero hoy el driver lee
el yaml y escribe los volcados por su cuenta. Mientras eso siga así, el
cruce vive AQUÍ y en ningún otro archivo del paquete: los demás importan
``compilerconfig`` desde este módulo, y cerrar la frontera es vaciar este
archivo (que el driver reciba la configuración ya cargada y un destino para
sus volcados).
"""

from __future__ import annotations

import os
from typing import Optional

from compiler.config import compilerconfig

#: dependencias que TODA compilación necesita (ninguna: el frontend completo
#: corre con la librería estándar, y la fase HIR tampoco: desde que el
#: '.phir' se escribe a mano, el compilador entero no necesita nada
#: instalado. Ver 'src/HIR/PROTOBUF_BRIDGE.md' secc. 2.
PHASE_DEPS: set[str] = set()


def load_config(source_path: Optional[str]) -> dict:
    """
    Configuración anclada al fuente: se busca el ``.suriaX_config.yaml``
    subiendo desde el directorio del ``.srcx`` (así compilar desde cualquier
    punto encuentra la MISMA config) NUNCA devuelve ``None``: en el peor caso
    genera la configuracion por defecto
    """
    start = os.path.dirname(os.path.abspath(source_path)) if source_path else None
    # Aquí había un 'except Exception' que tragaba cualquier fallo y compilaba
    # con la configuración por defecto sin decir nada. Los errores esperables
    # de un yaml ya viajan como diagnósticos CFG ('errors_of'), así que lo
    # único que ese except escondía eran fallos del propio compilador: ahora
    # suben y 'compile_source' los reporta como error interno (ICE000).
    return compilerconfig.reload_config(start_dir=start)


__all__ = ["compilerconfig", "PHASE_DEPS", "load_config"]
