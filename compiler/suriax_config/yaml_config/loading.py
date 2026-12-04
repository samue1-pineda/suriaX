"""Encontrar y cargar el .suriaX_config.yaml (con sus diagnósticos)."""

from __future__ import annotations

import os
from typing import List, Optional
from ..errors import CFG001, CFG002, CFG007, ConfigError
from ..validate import validate
from .defaults import CONFIG_FNAME, default_config


#: clave donde viajan los diagnosticos de la carga. Guion bajo = valor
#: resuelto en memoria, no parte del yaml que el usuario escribe (misma
#: convencion que ``_root`` y ``_extensions``).
ERRORS_KEY = "_errors"


def errors_of(config: Optional[dict]) -> List[ConfigError]:
    """Diagnosticos que dejo la carga de ``config`` (lista vacia si ninguno)."""
    return list((config or {}).get(ERRORS_KEY) or [])


def _find_config_file(start_dir: Optional[str] = None) -> Optional[str]:
    """Busca el ``.suriaX_config.yaml`` subiendo desde ``start_dir`` (o CWD)
    hasta la raíz del sistema — así compilar desde un subdirectorio del
    proyecto encuentra la MISMA config que compilar desde la raíz."""
    current = os.path.abspath(start_dir or os.getcwd())
    while True:
        candidate = os.path.join(current, CONFIG_FNAME)
        if os.path.isfile(candidate):
            return candidate
        parent = os.path.dirname(current)
        if parent == current:
            return None
        current = parent


def reload_config(path: Optional[str] = None, *, start_dir: Optional[str] = None) -> dict:
    """Carga la configuración desde ``.suriaX_config.yaml``.

    - ``path`` explícito gana; si no, se busca subiendo desde ``start_dir``
      (típicamente el directorio del ``.srcx``) o el CWD.
    - Sin archivo -> defaults (sin escribir nada en disco).
    - La config devuelta lleva ``_root``: la raíz contra la que se resuelven
      las rutas relativas (dir del yaml, o ``start_dir``/CWD si no hay yaml).
    """
    target = path or _find_config_file(start_dir)
    if target is None or not os.path.isfile(target):
        config = default_config()
        config["_root"] = os.path.abspath(start_dir or os.getcwd())
        config[ERRORS_KEY] = []
        return config

    root = os.path.dirname(os.path.abspath(target))
    config = default_config()
    errores: List[ConfigError] = []
    # Encontrar el archivo ya define la raiz del proyecto, pase lo que pase al
    # leerlo: perderla mandaria la resolucion de rutas al CWD del proceso.
    # Lo que ya NO se hace es seguir en silencio — una config que no dice lo
    # que su autor cree es peor que no tenerla, y el sintoma aparecia lejos
    # ("no se encontro la libreria X") sin pista del origen.
    data = None
    try:
        import yaml
    except ImportError:
        # ADVERTENCIA, no error: el frontend completo corre con la libreria
        # estandar (contrato de docs/source/getting_started.md), asi que no tener el lector de
        # yaml no puede impedir compilar. Pero callarlo es peor: el usuario
        # cree que su config se aplica y esta usando los valores por defecto.
        errores.append(ConfigError(
            CFG007,
            "hay un '.suriaX_config.yaml' pero falta 'pyyaml' para leerlo: la "
            "configuracion NO se esta aplicando y todo usa los valores por "
            "defecto -> pip install pyyaml",
            file=target, severity="warning",
        ))
    else:
        try:
            with open(target, "r", encoding="utf-8") as fh:
                data = yaml.safe_load(fh)
        except OSError as exc:
            errores.append(ConfigError(
                CFG001, f"no se pudo leer la configuracion: {exc}", file=target))
        except UnicodeDecodeError as exc:
            errores.append(ConfigError(
                CFG001, f"la configuracion no es UTF-8 valido: {exc}", file=target))
        except yaml.YAMLError as exc:
            marca = getattr(exc, "problem_mark", None)
            errores.append(ConfigError(
                CFG002,
                f"YAML malformado: {getattr(exc, 'problem', None) or exc}",
                file=target,
                line=(marca.line + 1) if marca else 1,
                column=(marca.column + 1) if marca else 1,
            ))

    if data is not None:
        errores.extend(validate(data, default_config(), archivo=target))
        # mezcla superficial sobre los defaults para tolerar archivos parciales.
        # Solo se aplica lo que VALIDA: aplicar un valor que ya se reporto como
        # erroneo haria que el compilador trabajara con datos que acaba de
        # rechazar.
        if not errores and isinstance(data, dict):
            config.update(data)
    config["_root"] = root
    config[ERRORS_KEY] = errores
    return config
