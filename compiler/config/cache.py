"""Caché persistente de build (``cache.dir``, por defecto ``./build/cache``) con su ``manifest.json``.

El manifiesto mapea ``ruta absoluta -> {path, mtime, size}`` y se invalida
por mtime + tamaño. Aún sin consumidores; la caché en memoria del linker
(``compiler/linker/cache.py``) es otra cosa.
"""

from __future__ import annotations

import json
import os
from typing import Optional

from .yaml_config import resolve_path

MANIFEST_FNAME = "manifest.json"


def cache_dir(config: Optional[dict]) -> str:
    cache_cfg = (config or {}).get("cache") or {}
    return resolve_path(config, cache_cfg.get("dir", "./build/cache"))


def cache_enabled(config: Optional[dict]) -> bool:
    cache_cfg = (config or {}).get("cache") or {}
    return bool(cache_cfg.get("enabled", True))


def ensure_cache_dir(config: Optional[dict]) -> str:
    """Crea (si hace falta) y devuelve el directorio de caché."""
    directory = cache_dir(config)
    os.makedirs(directory, exist_ok=True)
    return directory


def _manifest_path(config: Optional[dict]) -> str:
    return os.path.join(cache_dir(config), MANIFEST_FNAME)


def load_manifest(config: Optional[dict]) -> dict:
    path = _manifest_path(config)
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}  # manifiesto corrupto: se regenera, nunca se aborta por caché


def save_manifest(config: Optional[dict], manifest: dict) -> None:
    ensure_cache_dir(config)
    with open(_manifest_path(config), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)


def stamp(path: str) -> Optional[dict]:
    """Huella barata de un archivo origen (mtime + size), o ``None``."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    return {"path": path, "mtime": st.st_mtime, "size": st.st_size}


def is_fresh(manifest: dict, key: str) -> bool:
    """¿La entrada ``key`` del manifiesto sigue vigente?"""
    entry = manifest.get(key)
    if not entry:
        return False
    current = stamp(entry.get("path", key))
    return (
        current is not None
        and current["mtime"] == entry.get("mtime")
        and current["size"] == entry.get("size")
    )


def verify_cache(config: Optional[dict]) -> dict:
    """Poda del manifiesto las entradas obsoletas y devuelve ``{"dir",
    "total", "fresh", "pruned"}``. Nunca lanza: una caché rota se descarta."""
    if not cache_enabled(config):
        return {"dir": cache_dir(config), "total": 0, "fresh": 0, "pruned": 0}

    manifest = load_manifest(config)
    fresh = {k: v for k, v in manifest.items() if is_fresh(manifest, k)}
    pruned = len(manifest) - len(fresh)
    if pruned:
        save_manifest(config, fresh)
    return {
        "dir": cache_dir(config),
        "total": len(manifest),
        "fresh": len(fresh),
        "pruned": pruned,
    }


__all__ = [
    "cache_dir", "cache_enabled", "ensure_cache_dir",
    "load_manifest", "save_manifest", "stamp", "is_fresh", "verify_cache",
    "MANIFEST_FNAME",
]
