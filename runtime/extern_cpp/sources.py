"""Juntar los bloques #extern cpp y sus prototipos en un fuente C++."""

from __future__ import annotations

import subprocess
import sys
from typing import Any, List, Optional, Tuple


def _blocks(image) -> List[Tuple[str, str, int]]:
    """Los ``#extern cpp`` de TODA la imagen: ``(unidad, fuente, línea)``.

    También los de las librerías: una librería que trae C++ es C++ que el
    programa necesita, igual que sus funciones.
    """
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
    """Las banderas que declaran los propios bloques (``requires(...)``).

    Se recogen de TODA la imagen y en orden de unidad, sin deduplicar más
    que lo repetido literal: quien trae el C++ es quien sabe de qué depende,
    y así el consumidor de una librería que usa X11 no tiene que enterarse
    de que existe X11.

    Van ANTES que las del proyecto en la línea de compilación por la misma
    razón por la que el yaml del usuario manda: si las dos dicen algo del
    mismo asunto, la última palabra la tiene quien compila.
    """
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
    """La unidad de traducción, con ``#line`` al ``.srcx`` de cada bloque.

    Los ``#line`` no son cosmética: hacen que un error del compilador de C++
    apunte al archivo que el usuario escribió y no a este intermedio. Es la
    misma regla que aplica ``suriax-hir --emit-cpp``.
    """
    partes = [
        "// Generado por suriaX: los bloques '#extern cpp' del programa.",
        "// No se edita a mano — se regenera en cada compilacion.",
        "//",
        "// Los '#line' hacen que los errores del compilador de C++ apunten",
        "// al .srcx del usuario y no a este archivo.",
        "//",
        # Las banderas van AQUI, en el propio archivo generado, y no solo en
        # la orden de compilacion: son parte de como se construyo esto, asi
        # que un cambio de banderas cambia el archivo y la cache se invalida
        # sola. Sin esto, anadir '-lX11' no reconstruia nada y el '.so' viejo
        # fallaba al cargar por un simbolo que ya deberia estar.
        f"// compilador: {compilador or '(ninguno)'}",
        f"// banderas: {' '.join(flags) if flags else '(ninguna)'}",
        "",
    ]
    for archivo, raw, linea in bloques:
        partes.append(f'#line {linea} "{archivo}"')
        partes.append(raw if raw.endswith("\n") else raw + "\n")
    return "\n".join(partes)


def _target_path(compilador: str) -> str:
    """Para qué máquina produce ``compilador`` (``-dumpmachine``), o "".

    Lo entienden g++ y clang++. Hace falta saberlo en Windows, donde hay dos
    ABI con reglas distintas para exportar un símbolo.
    """
    try:
        proceso = subprocess.run([compilador, "-dumpmachine"], capture_output=True,
                                 text=True, encoding="utf-8", errors="replace", timeout=60)
    except (OSError, subprocess.SubprocessError):
        return ""
    return proceso.stdout.strip() if proceso.returncode == 0 else ""


def _settings(objetivo: str, flags: List[str]) -> List[str]:
    """Las banderas que la MÁQUINA exige además de las del usuario.

    Una biblioteca de 32 bits no se carga en un proceso de 64: si el
    compilador produce por defecto para i686 (el clang de Windows lo hace) y
    quien la va a cargar es de 64 bits, se pide ``-m64``. Quien escribió
    ``-m32`` o ``-m64`` a mano ya decidió.
    """
    if any(f in ("-m32", "-m64") or f.startswith("--target") for f in flags):
        return []
    de_32 = objetivo.startswith(("i386", "i486", "i586", "i686"))
    return ["-m64"] if de_32 and sys.maxsize > 2 ** 32 else []
