"""Archivos y carpetas: leer, escribir, listar, borrar, renombrar, fecha."""

from __future__ import annotations

import os
from typing import Any, Dict, List
from ..errors import FileAccessError, IndexOutOfRangeError
from ..memory.block import Block


#: la última carpeta listada, para no releerla en cada '__entrada__'
_LISTING_CACHE: Dict[str, List[str]] = {}


def _read_file(ruta: Any) -> str:
    ruta = str(ruta)
    if os.path.isdir(ruta):
        raise FileAccessError(f"'{ruta}' es una carpeta, no un archivo")
    try:
        with open(ruta, encoding="utf-8", newline="") as fh:
            return fh.read()
    except FileNotFoundError:
        raise FileAccessError(f"no existe el archivo '{ruta}'") from None
    except UnicodeDecodeError:
        raise FileAccessError(f"'{ruta}' no es texto UTF-8") from None
    except OSError:
        raise FileAccessError(f"no se pudo leer '{ruta}'") from None


def _file_size(ruta: Any) -> int:
    ruta = str(ruta)
    if os.path.isdir(ruta):
        raise FileAccessError(f"'{ruta}' es una carpeta, no un archivo")
    if not os.path.exists(ruta):
        raise FileAccessError(f"no existe el archivo '{ruta}'")
    try:
        return os.path.getsize(ruta)
    except OSError:
        raise FileAccessError(f"no se pudo leer '{ruta}'") from None


def _read_bytes(ruta: Any, bloque: Any, n: Any) -> None:
    """Los ``n`` primeros bytes de ``ruta``, en las celdas de ``bloque``."""
    ruta = str(ruta)
    try:
        with open(ruta, "rb") as fh:
            datos = fh.read(n)
    except FileNotFoundError:
        raise FileAccessError(f"no existe el archivo '{ruta}'") from None
    except OSError:
        raise FileAccessError(f"no se pudo leer '{ruta}'") from None
    if not isinstance(bloque, Block) or len(datos) != n or n > len(bloque):
        raise FileAccessError(f"no se pudo leer '{ruta}'")
    for i, octeto in enumerate(datos):
        bloque.cells[i].write(octeto)


def _write_bytes(ruta: Any, bloque: Any, n: Any) -> None:
    """Las ``n`` primeras celdas de ``bloque``, como bytes, en ``ruta``."""
    ruta = str(ruta)
    if not isinstance(bloque, Block) or n > len(bloque):
        raise FileAccessError(f"no se pudo escribir '{ruta}'")
    datos = bytes((c.value or 0) & 0xFF for c in bloque.cells[:n])
    try:
        with open(ruta, "wb") as fh:
            fh.write(datos)
    except OSError:
        raise FileAccessError(f"no se pudo escribir '{ruta}'") from None


def _write_file(ruta: Any, texto: Any) -> None:
    ruta = str(ruta)
    try:
        with open(ruta, "w", encoding="utf-8", newline="") as fh:
            fh.write(str(texto))
    except OSError:
        raise FileAccessError(f"no se pudo escribir '{ruta}'") from None


def _exists(ruta: Any) -> bool:
    return os.path.exists(str(ruta))


def _make_dir(ruta: Any) -> None:
    """``mkdir -p``: crea la carpeta y las que le falten; si ya existe, nada.
    Un archivo con ese nombre, o una ruta que no se puede crear, es
    ``ErrorDeArchivo`` (el mismo mensaje que la VM)."""
    ruta = str(ruta)
    try:
        os.makedirs(ruta, exist_ok=True)
    except OSError:
        raise FileAccessError(f"no se pudo crear la carpeta '{ruta}'") from None
    if not os.path.isdir(ruta):
        raise FileAccessError(f"no se pudo crear la carpeta '{ruta}'")


def _listing(ruta: str) -> List[str]:
    if not os.path.exists(ruta):
        raise FileAccessError(f"no existe la carpeta '{ruta}'")
    if not os.path.isdir(ruta):
        raise FileAccessError(f"'{ruta}' no es una carpeta")
    try:
        return sorted(os.listdir(ruta))
    except OSError:
        raise FileAccessError(f"no se pudo listar '{ruta}'") from None


def _entry_count(ruta: Any) -> int:
    ruta = str(ruta)
    _LISTING_CACHE.clear()
    _LISTING_CACHE[ruta] = _listing(ruta)
    return len(_LISTING_CACHE[ruta])


def _entry_at(ruta: Any, i: Any) -> str:
    ruta = str(ruta)
    nombres = _LISTING_CACHE.get(ruta)
    if nombres is None:
        nombres = _LISTING_CACHE[ruta] = _listing(ruta)
    if not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < len(nombres):
        raise IndexOutOfRangeError(
            f"entrada {i} fuera de rango [0, {len(nombres)})")
    return nombres[i]


# --- stdlib/sistema/archivos: borrar, renombrar, fecha de modificación -------- #

def _delete(ruta: Any) -> None:
    """Un archivo, o una carpeta VACÍA. Una carpeta con cosas dentro no se
    borra: vaciarla es una decisión del programa, no un efecto secundario.
    Lo que no existe tampoco: borrar algo que no estaba suele ser un error
    de ruta, y decirlo cuesta menos que buscarlo después."""
    ruta = str(ruta)
    if not os.path.lexists(ruta):
        raise FileAccessError(f"no existe '{ruta}'")
    try:
        if os.path.isdir(ruta) and not os.path.islink(ruta):
            os.rmdir(ruta)
        else:
            os.remove(ruta)
    except OSError:
        motivo = ("la carpeta no está vacía"
                  if os.path.isdir(ruta) and os.listdir(ruta) else "no se pudo")
        raise FileAccessError(f"no se pudo borrar '{ruta}': {motivo}") from None


def _rename(origen: Any, destino: Any) -> None:
    """Mueve ``origen`` a ``destino`` de UNA vez: quien mire ve el archivo
    viejo o el nuevo, nunca uno a medias. Si ``destino`` existe (y es un
    archivo) se reemplaza. Es la forma de escribir un archivo sin que un
    fallo a medio camino lo deje roto: escribir un temporal y renombrarlo."""
    origen, destino = str(origen), str(destino)
    if not os.path.lexists(origen):
        raise FileAccessError(f"no existe '{origen}'")
    try:
        os.replace(origen, destino)
    except OSError:
        raise FileAccessError(
            f"no se pudo renombrar '{origen}' a '{destino}'") from None


def _modified_ms(ruta: Any) -> int:
    """Cuándo cambió por última vez, en MILISEGUNDOS desde 1970 (UTC): la
    misma unidad que ``tiempo.ahora()``, para poder compararlos."""
    ruta = str(ruta)
    try:
        return os.stat(ruta).st_mtime_ns // 1_000_000
    except FileNotFoundError:
        raise FileAccessError(f"no existe '{ruta}'") from None
    except OSError:
        raise FileAccessError(f"no se pudo leer la fecha de '{ruta}'") from None
