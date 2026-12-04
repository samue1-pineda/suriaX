"""Juntar los bloques #extern cpp y sus prototipos en un fuente C++."""

from __future__ import annotations

import subprocess
import sys
from typing import Any, List, Optional, Tuple


def _blocks(image) -> List[Tuple[str, str, int]]:
    """Los ``#extern cpp`` de toda la imagen, librerías incluidas: ``(archivo, fuente, línea)``."""
    salida: List[Tuple[str, str, int]] = []
    unidades = [image.main] + [u for u in image.units.values()
                               if u is not image.main]
    for unidad in unidades:
        for item in unidad.module.items:
            if item.WhichOneof("node") != "extern_block":
                continue
            bloque = item.extern_block
            if bloque.target != "cpp":
                continue
            salida.append((unidad.module.source_file, bloque.raw, item.ln))
    return salida


def _requirements(image) -> List[str]:
    """Las banderas que declaran los propios bloques (``requires(...)``), en orden de unidad y sin repetir."""
    salida: List[str] = []
    unidades = [image.main] + [u for u in image.units.values()
                               if u is not image.main]
    for unidad in unidades:
        for item in unidad.module.items:
            if item.WhichOneof("node") != "extern_block":
                continue
            if item.extern_block.target != "cpp":
                continue
            for flag in item.extern_block.requires:
                if flag not in salida:
                    salida.append(flag)
    return salida


def _prototypes(image) -> List[Any]:
    """Las funciones SIN cuerpo de la imagen: los contratos por cumplir."""
    salida: List[Any] = []
    unidades = [image.main] + [u for u in image.units.values()
                               if u is not image.main]
    for unidad in unidades:
        for item in unidad.module.items:
            if item.WhichOneof("node") != "function":
                continue
            fn = item.function
            if not fn.HasField("body"):
                salida.append((unidad, fn))
    return salida


def _fuente(bloques: List[Tuple[str, str, int]], flags: List[str],
            compilador: Optional[str] = None) -> str:
    """La unidad de traducción, con ``#line`` al ``.srcx`` de cada bloque (como ``suriax-hir --emit-cpp``)."""
    partes = [
        "// Generado por suriaX: los bloques '#extern cpp' del programa.",
        "// No se edita a mano — se regenera en cada compilacion.",
        "//",
        "// Los '#line' hacen que los errores del compilador de C++ apunten",
        "// al .srcx del usuario y no a este archivo.",
        "//",
        # el compilador y las banderas van en el archivo: si cambian, cambia
        # el '.cpp' y la caché del '.so' se invalida sola
        f"// compilador: {compilador or '(ninguno)'}",
        f"// banderas: {' '.join(flags) if flags else '(ninguna)'}",
        "",
    ]
    for archivo, raw, linea in bloques:
        partes.append(f'#line {linea} "{archivo}"')
        partes.append(raw if raw.endswith("\n") else raw + "\n")
    return "\n".join(partes)


def _target_path(compilador: str) -> str:
    """Para qué máquina produce ``compilador`` (``-dumpmachine`` de g++/clang++), o ``""``."""
    try:
        proceso = subprocess.run([compilador, "-dumpmachine"], capture_output=True,
                                 text=True, encoding="utf-8", errors="replace", timeout=60)
    except (OSError, subprocess.SubprocessError):
        return ""
    return proceso.stdout.strip() if proceso.returncode == 0 else ""


def _settings(objetivo: str, flags: List[str]) -> List[str]:
    """Las banderas que la máquina exige además de las del usuario.

    ``-m64`` si el compilador produce 32 bits por defecto (el clang de Windows)
    y el proceso es de 64; nada si el usuario ya escribió ``-m32``/``-m64``/``--target``.
    """
    if any(f in ("-m32", "-m64") or f.startswith("--target") for f in flags):
        return []
    de_32 = objetivo.startswith(("i386", "i486", "i586", "i686"))
    return ["-m64"] if de_32 and sys.maxsize > 2 ** 32 else []
