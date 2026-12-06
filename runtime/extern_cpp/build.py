"""Compilar el fuente a una librería compartida."""

from __future__ import annotations

import os
import struct
import subprocess
from typing import List, Optional
from .sources import _settings, _target_path
from .toolchain import _cpp_standard


#: Nombre de la biblioteca que se construye, dentro del directorio de dumps.
_MODULE_PREFIX = "extern_cpp"


def definidos_coff(contenido: bytes) -> List[str]:
    """Los símbolos externos que define un objeto COFF (``.obj`` de Windows).

    Cabecera de 20 bytes (56 con ``/bigobj``) y símbolos de 18 (20); un
    símbolo está definido si su sección es > 0 y es externo si su clase es 2;
    el nombre va en línea o en la tabla de cadenas; en 32 bits se le quita el
    ``_`` de C. Misma lectura que ``backend/src/externo.cpp``.
    """
    if len(contenido) < 20:
        return []
    firma1, firma2 = struct.unpack_from("<HH", contenido, 0)
    if firma1 == 0 and firma2 == 0xFFFF:          # /bigobj
        if len(contenido) < 56:
            return []
        maquina = struct.unpack_from("<H", contenido, 6)[0]
        tabla, cuantos = struct.unpack_from("<II", contenido, 48)
        tam, formato = 20, "<8sIiHBB"
    else:
        maquina = firma1
        tabla, cuantos = struct.unpack_from("<II", contenido, 8)
        tam, formato = 18, "<8sIhHBB"
    cadenas = tabla + cuantos * tam
    salida: List[str] = []
    i = 0
    while i < cuantos:
        base = tabla + i * tam
        if base + tam > len(contenido):
            break
        nombre, _valor, seccion, _tipo, clase, aux = struct.unpack_from(
            formato, contenido, base)
        if clase == 2 and seccion > 0:
            if nombre[:4] == b"\0\0\0\0":
                desde = cadenas + struct.unpack_from("<I", nombre, 4)[0]
                hasta = contenido.find(b"\0", desde)
                texto = contenido[desde:hasta if hasta >= 0 else len(contenido)]
            else:
                texto = nombre.rstrip(b"\0")
            simbolo = texto.decode("utf-8", "replace")
            if maquina == 0x14C and simbolo.startswith("_"):
                simbolo = simbolo[1:]
            salida.append(simbolo)
        i += 1 + aux
    return salida


def _build(fuente: str, destino_dir: str, flags: List[str],
               compilador: Optional[str],
               nombres: Optional[List[str]] = None) -> _binding.Report:
    """Escribe el ``.cpp`` y lo compila a una biblioteca compartida, salvo que no haya cambiado.

    ``nombres`` son los prototipos del programa: con la ABI de MSVC son lo que
    se exporta (ver :func:`definidos_coff`).
    """
    report = _binding.Report()
    if compilador is None:
        report.error = (
            "no hay compilador de C++ que usar: escribe uno en "
            "'toolchain.cxx_compiler' del .suriaX_config.yaml, exporta $CXX, "
            "o instala g++/clang++. El bloque '#extern cpp' viaja igual, "
            "pero sin compilador no se puede construir")
        return report

    os.makedirs(destino_dir, exist_ok=True)
    cpp = os.path.join(destino_dir, _MODULE_PREFIX + ".cpp")
    so = os.path.join(destino_dir, _MODULE_PREFIX + ".so")

    previo = None
    if os.path.isfile(cpp):
        with open(cpp, encoding="utf-8") as fh:
            previo = fh.read()
    if previo != fuente:
        with open(cpp, "w", encoding="utf-8") as fh:
            fh.write(fuente)
    elif os.path.isfile(so) and os.path.getmtime(so) >= os.path.getmtime(cpp):
        report.biblioteca = so
        return report

    estandar = f"-std=c++{_cpp_standard()}"
    objetivo = _target_path(compilador)
    banderas = _settings(objetivo, flags) + list(flags)

    def correr(orden: List[str]) -> Optional[str]:
        try:
            # MSVC escribe en la página de códigos de la consola, no en UTF-8
            proceso = subprocess.run(orden, capture_output=True, text=True,
                                     encoding="utf-8", errors="replace", timeout=300)
        except (OSError, subprocess.SubprocessError) as exc:
            return f"no se pudo invocar a '{compilador}': {exc}"
        if proceso.returncode != 0:
            return "el bloque '#extern cpp' no compila:\n" + proceso.stderr.strip()
        return None

    if "msvc" in objetivo:
        # primero el objeto, para saber qué define: '/EXPORT' de un símbolo
        # que no existe rompe el enlazado
        obj = os.path.join(destino_dir, _MODULE_PREFIX + ".obj")
        error = correr([compilador, "-c", estandar, "-O1", cpp, "-o", obj, *banderas])
        if error is None:
            with open(obj, "rb") as fh:
                definidos = set(definidos_coff(fh.read()))
            exportar = [f"-Wl,/EXPORT:{n}" for n in (nombres or []) if n in definidos]
            error = correr([compilador, "-shared", obj, "-o", so, *banderas, *exportar])
    else:
        # '-fPIC' es de ELF: el clang de Windows lo rechaza
        pic = [] if os.name == "nt" else ["-fPIC"]
        error = correr([compilador, "-shared", *pic, estandar, "-O1", cpp, "-o", so,
                        *banderas])
    if error is not None:
        report.error = error
        return report
    report.biblioteca = so
    return report


from . import binding as _binding  # noqa: E402  (al final: el ciclo se cierra con el módulo ya completo)
