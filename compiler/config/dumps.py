"""Volcados del compilador en ``output.dumps_dir`` (``./dumps``): AST-tipado, tokens, ``.phir`` y vistas del HIR."""

from __future__ import annotations

import os
from typing import List, Optional

from .yaml_config import resolve_path


def dumps_dir(config: Optional[dict]) -> str:
    """Carpeta de volcados según la config (creada bajo demanda)."""
    output_cfg = (config or {}).get("output") or {}
    return resolve_path(config, output_cfg.get("dumps_dir", "./dumps"))


def _target_path(config: Optional[dict], source_path: str, suffix: str,
                 explicit: Optional[str]) -> str:
    """Ruta final de un volcado: la explícita del usuario o
    ``<dumps_dir>/<basename del fuente><suffix>``. En los dos casos crea la
    carpeta destino."""
    if explicit:
        directory = os.path.dirname(os.path.abspath(explicit))
        if directory:
            os.makedirs(directory, exist_ok=True)
        return explicit
    base = os.path.basename(source_path)
    directory = dumps_dir(config)
    os.makedirs(directory, exist_ok=True)
    return os.path.join(directory, base + suffix)


def dump_ast_json(program, *, source_path: str, config: Optional[dict] = None,
                  out_path: Optional[str] = None) -> str:
    """Vuelca el AST(-tipado) a JSON y devuelve la ruta escrita."""
    # diferido: no cargar el frontend salvo que se use
    import sys
    v0_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if v0_root not in sys.path:  # pragma: no cover - compiler/main.py ya lo inserta
        sys.path.insert(0, v0_root)
    from compiler.syntax.ast_json import to_json

    target = _target_path(config, source_path, ".ast.json", out_path)
    with open(target, "w", encoding="utf-8") as fh:
        fh.write(to_json(program))
        fh.write("\n")
    return target


def _escribe_entero(destino: str, datos: bytes) -> None:
    """Escribe ``datos`` en ``destino`` de forma atómica (temporal + rename),
    para que otra compilación concurrente no lo lea a medias.

    En Windows el rename falla si otro proceso tiene el destino abierto; como
    el contenido es el mismo (el HIR es reproducible), se reintenta un momento
    y, si sigue abierto, se deja el que hay.
    """
    import tempfile
    import time

    carpeta = os.path.dirname(os.path.abspath(destino))
    fd, temporal = tempfile.mkstemp(dir=carpeta, prefix=".phir-",
                                    suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(datos)
        for intento in range(20):
            try:
                os.replace(temporal, destino)
                return
            except PermissionError:
                if intento == 19:
                    raise
                time.sleep(0.05)
    except PermissionError:
        if os.path.isfile(destino):
            with open(destino, "rb") as fh:
                if fh.read() == datos:
                    return
        raise
    finally:
        if os.path.exists(temporal):
            os.remove(temporal)


def dump_hir(data: bytes, *, source_path: str, config: Optional[dict] = None,
             out_path: Optional[str] = None,
             text: Optional[str] = None) -> str:
    """Escribe el HIR serializado en ``<fuente>.phir`` y, con ``text``, su
    formato de texto en ``<fuente>.phir.txt``."""
    target = _target_path(config, source_path, ".phir", out_path)
    _escribe_entero(target, data)
    if text is not None:
        with open(target + ".txt", "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.write("\n")
    return target


def hir_pretty_path(*, source_path: str, config: Optional[dict] = None,
                    out_path: Optional[str] = None) -> str:
    """Ruta de la vista legible del HIR (``<fuente>.phir.pretty``). Devuelve
    la ruta y no escribe: la vista se escribe en streaming desde
    ``compiler.hir.pretty``."""
    return _target_path(config, source_path, ".phir.pretty", out_path)


def dump_tokens_txt(tokens: List, *, source_path: str, config: Optional[dict] = None,
                    out_path: Optional[str] = None) -> str:
    """Vuelca los tokens a un ``.txt`` con el formato de ``#test lexer`` y
    devuelve la ruta escrita."""
    target = _target_path(config, source_path, ".tokens.txt", out_path)
    with open(target, "w", encoding="utf-8") as fh:
        fh.write(f"=== tokens ({len(tokens)}) — {source_path} ===\n")
        for i, tok in enumerate(tokens):
            fh.write(f"[{i:>4}] {tok!r}\n")
    return target


__all__ = ["dumps_dir", "dump_ast_json", "dump_hir", "dump_tokens_txt",
           "hir_pretty_path"]
