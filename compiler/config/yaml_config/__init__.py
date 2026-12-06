"""El ``.suriaX_config.yaml``: esquema (``default_config``), generación, carga y resolución de rutas.

Toda ruta relativa del yaml se resuelve contra la raíz del proyecto (el
directorio del yaml, o el del fuente sin yaml), guardada en ``_root``;
:func:`resolve_path` es la regla.
"""

from __future__ import annotations

from .defaults import CONFIG_FNAME, default_config, generate_config
from .loading import ERRORS_KEY, errors_of, _find_config_file, reload_config
from .paths import project_root, resolve_path

__all__ = ["CONFIG_FNAME", "ERRORS_KEY", "default_config", "generate_config", "reload_config", "errors_of", "project_root", "resolve_path"]
