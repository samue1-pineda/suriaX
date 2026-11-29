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
    """Los símbolos EXTERNOS que un objeto COFF (``.obj`` de Windows) define.

    Con la ABI de MSVC una DLL no exporta nada que no se marque
    (``__declspec(dllexport)``), y un ``extern "C"`` corriente no lo está: la
    biblioteca se construía y no traía ni un símbolo. Se exporta lo que el
    programa declara como prototipo y el objeto de verdad define; saber qué
    define exige leer su tabla de símbolos, que en COFF es simple:

    * cabecera normal (20 bytes) o ``/bigobj`` (56), y los símbolos de 18 o 20
      bytes a partir de ``PointerToSymbolTable``;
    * un símbolo está DEFINIDO si su sección es > 0, y es EXTERNO si su clase
      de almacenamiento es 2; su nombre va en línea (8 bytes) o en la tabla
      de cadenas que sigue a los símbolos;
    * en 32 bits el nombre de C lleva un ``_`` delante, que se quita.

    Es la misma lectura que hace ``backend/src/externo.cpp`` para la VM.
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
               nombres: Optional[List[str]] = None) -> Report:
    """Escribe el ``.cpp`` y lo compila a una biblioteca compartida.

    ``nombres`` son los prototipos del programa: con un toolchain de ABI de
    MSVC son lo que se exporta (ver :func:`definidos_coff`).
    """
    report = Report()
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
        # nada cambio: invocar al compilador de C++ en cada ejecucion
        # convertiria un programa de milisegundos en uno de segundos.
        report.biblioteca = so
        return report

    # el MISMO estándar que el resto del proyecto (version.py): un bloque en
    # otro estándar que el backend que lo enlace es un conflicto esperando
    estandar = f"-std=c++{_cpp_standard()}"
    objetivo = _target_path(compilador)
    banderas = _settings(objetivo, flags) + list(flags)

    def correr(orden: List[str]) -> Optional[str]:
        try:
            # los mensajes del compilador de C++ pueden no venir en UTF-8
            # (MSVC escribe en la página de códigos de la consola): lo que no
            # se decodifica se reemplaza en vez de tumbar la compilación
            proceso = subprocess.run(orden, capture_output=True, text=True,
                                     encoding="utf-8", errors="replace", timeout=300)
        except (OSError, subprocess.SubprocessError) as exc:
            return f"no se pudo invocar a '{compilador}': {exc}"
        if proceso.returncode != 0:
            return "el bloque '#extern cpp' no compila:\n" + proceso.stderr.strip()
        return None

    if "msvc" in objetivo:
        # ABI de MSVC: primero el objeto, para saber que define, y despues la
        # DLL exportando justo eso ('/EXPORT' de un simbolo que no existe
        # rompe el enlazado, por eso no se exportan todos los prototipos)
        obj = os.path.join(destino_dir, _MODULE_PREFIX + ".obj")
        error = correr([compilador, "-c", estandar, "-O1", cpp, "-o", obj, *banderas])
        if error is None:
            with open(obj, "rb") as fh:
                definidos = set(definidos_coff(fh.read()))
            exportar = [f"-Wl,/EXPORT:{n}" for n in (nombres or []) if n in definidos]
            error = correr([compilador, "-shared", obj, "-o", so, *banderas, *exportar])
    else:
        # '-fPIC' es de ELF: en Windows (MinGW) el codigo ya es reubicable y
        # un clang de Windows lo rechaza
        pic = [] if os.name == "nt" else ["-fPIC"]
        error = correr([compilador, "-shared", *pic, estandar, "-O1", cpp, "-o", so,
                        *banderas])
    if error is not None:
        report.error = error
        return report
    report.biblioteca = so
    return report
