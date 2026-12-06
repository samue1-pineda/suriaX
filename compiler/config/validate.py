"""Validación del ``.suriaX_config.yaml`` contra el esquema derivado de ``default_config()``.

En orden: raíz mapa (``CFG003``), clave conocida (``CFG004``), tipo del
defecto (``CFG005``), valor admitido de una clave enumerada (``CFG006``).
No lanza: devuelve los diagnósticos.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from .errors import CFG003, CFG004, CFG005, CFG006, ConfigError

#: Claves cuyo valor pertenece a un conjunto cerrado. La ruta va con puntos,
#: igual que se lee el yaml anidado.
ENUMERADOS: Dict[str, Tuple[str, ...]] = {
    "target": ("native", "wasm", "interp"),
    "optimization": ("O0", "O1", "O2", "O3"),
    "platform": ("win32", "linux", "macos", "unknown"),
    "codegen.artifact": ("o", "exe", "wasm"),
    "visualization.format": ("text", "json", "dot"),
}

#: Claves internas que el compilador pone en memoria (empiezan por ``_``);
#: en un yaml se ignoran, porque un volcado de la config puede incluirlas.
_INTERNAS = ("_",)


def _tipo_legible(valor: Any) -> str:
    return {dict: "un mapa", list: "una lista", str: "una cadena",
            bool: "un booleano", int: "un entero",
            float: "un número"}.get(type(valor), type(valor).__name__)


def _compatible(valor: Any, defecto: Any) -> bool:
    """¿``valor`` sirve donde el esquema espera algo como ``defecto``?

    Por familia: un ``int`` vale por un ``float``; ``bool`` aparte, porque en
    Python es subclase de ``int``.
    """
    if isinstance(defecto, bool):
        return isinstance(valor, bool)
    if isinstance(defecto, (int, float)):
        return isinstance(valor, (int, float)) and not isinstance(valor, bool)
    if isinstance(defecto, dict):
        return isinstance(valor, dict)
    if isinstance(defecto, list):
        return isinstance(valor, list)
    if isinstance(defecto, str):
        return isinstance(valor, str)
    return True  # el defecto es None: la clave admite cualquier cosa


def _sugerencia(clave: str, conocidas: Any) -> str:
    """La clave conocida más parecida, si la hay, para sugerirla."""
    import difflib
    cercanas = difflib.get_close_matches(clave, list(conocidas), n=1, cutoff=0.7)
    return f" — ¿querías decir '{cercanas[0]}'?" if cercanas else ""


def _validar_mapa(datos: dict, esquema: dict, ruta: str,
                  archivo: Optional[str], errores: List[ConfigError]) -> None:
    for clave, valor in datos.items():
        if not isinstance(clave, str) or clave.startswith(_INTERNAS):
            continue
        completa = f"{ruta}.{clave}" if ruta else clave
        if clave not in esquema:
            errores.append(ConfigError(
                CFG004,
                f"clave desconocida '{completa}' en la configuración"
                f"{_sugerencia(clave, esquema)}",
                file=archivo,
            ))
            continue
        defecto = esquema[clave]
        if not _compatible(valor, defecto):
            errores.append(ConfigError(
                CFG005,
                f"'{completa}' debe ser {_tipo_legible(defecto)} y se "
                f"encontró {_tipo_legible(valor)} ({valor!r})",
                file=archivo,
            ))
            continue
        admitidos = ENUMERADOS.get(completa)
        if admitidos is not None and valor not in admitidos:
            errores.append(ConfigError(
                CFG006,
                f"'{completa}' no admite {valor!r}; los valores válidos son: "
                f"{', '.join(admitidos)}",
                file=archivo,
            ))
            continue
        if isinstance(defecto, dict) and isinstance(valor, dict):
            _validar_mapa(valor, defecto, completa, archivo, errores)


def validate(datos: Any, esquema: dict, *,
             archivo: Optional[str] = None) -> List[ConfigError]:
    """Diagnósticos de ``datos`` contra ``esquema``. Lista vacía = todo bien."""
    errores: List[ConfigError] = []
    if not isinstance(datos, dict):
        errores.append(ConfigError(
            CFG003,
            f"la raíz del archivo debe ser un mapa 'clave: valor' y se "
            f"encontró {_tipo_legible(datos)}",
            file=archivo,
        ))
        return errores
    _validar_mapa(datos, esquema, "", archivo, errores)
    return errores


__all__ = ["ENUMERADOS", "validate"]
