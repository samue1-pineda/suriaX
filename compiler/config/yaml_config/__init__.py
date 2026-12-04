"""Formato de compilación ``.suriaX_config.yaml``: esquema, generación y carga.

Módulo del paquete ``config/``. Es la ÚNICA fuente de verdad del esquema de
configuración; cualquier fase que necesite una ruta o un flag lo consulta
aquí, nunca hardcodeado.

**Resolución de rutas (fix de la búsqueda "extraña")**: toda ruta relativa
del yaml (``libraries.libsrx_paths``, ``output.*``, ``logging.dir``,
``cache.dir``) se resuelve **relativa a la raíz del proyecto** — el
directorio donde vive el ``.suriaX_config.yaml`` (o el CWD si no hay
archivo de config). Antes se resolvían contra el CWD del proceso, así que
compilar desde otro directorio cambiaba silenciosamente dónde se buscaban
las librerías. La configuración cargada lleva ``_root`` con esa raíz;
:func:`resolve_path` centraliza la regla.
"""

# Este paquete reemplaza al modulo yaml_config.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .defaults import CONFIG_FNAME, default_config, generate_config
from .loading import ERRORS_KEY, errors_of, _find_config_file, reload_config
from .paths import project_root, resolve_path

__all__ = ["CONFIG_FNAME", "ERRORS_KEY", "default_config", "generate_config", "reload_config", "errors_of", "project_root", "resolve_path"]
