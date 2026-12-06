"""Paquetes: una carpeta de librerías expuesta bajo el alias de su archivo padre.

El padre (``main.libsrx`` o ``<carpeta>.libsrx``) termina en ``#export
package as <alias>``; cada otro ``.libsrx`` de la carpeta es un submódulo
con el nombre de su propio ``#export``. Un solo nivel.
"""

from __future__ import annotations

import os
from typing import List, Optional

from compiler.sema.symbol_table import Symbol, SymbolKind
from . import cache
from .library import LoadedLibrary
from .loader import parse_and_collect
from .resolver import LIBSRX_EXT


def load_package(pkg_name: str, dir_path: str, parent_path: str, config,
                 errors: List, notes, ln: int,
                 col: int) -> Optional[LoadedLibrary]:
    """Carga la carpeta-paquete ``dir_path``: el padre (``parent_path``, ya
    localizado por ``resolver.find_library``) y un submódulo por cada otro
    ``.libsrx``. ``None`` si el padre no carga; el alias lo valida quien llama.
    """
    parent = parse_and_collect(pkg_name, parent_path, config, errors, notes,
                               ln, col, expect_package=True)
    if parent is None:
        return None

    package = LoadedLibrary(
        alias=parent.alias, path=dir_path,
        values=dict(parent.values), types=dict(parent.types),
        hooks=dict(parent.hooks), dunders=dict(parent.dunders),
    )

    parent_base = os.path.basename(parent_path)
    for entry in sorted(os.listdir(dir_path)):
        if not entry.endswith(LIBSRX_EXT) or entry == parent_base:
            continue
        sub_path = os.path.abspath(os.path.join(dir_path, entry))
        sub = cache.get(sub_path)
        if sub is None:
            if cache.has_failed(sub_path):
                # roto y ya reportado: no se reparsea ni se duplica
                package.fallidos[entry[: -len(LIBSRX_EXT)]] = []
                continue
            # el alias lo da su '#export', no el nombre del archivo
            stem = entry[: -len(LIBSRX_EXT)]
            # 'cargando': un ciclo entre hermanos se detecta (ver '_hermano')
            cache.mark_loading(sub_path)
            propios: List = []
            try:
                sub = parse_and_collect(stem, sub_path, config, propios, notes,
                                        ln, col, expect_package=False)
            finally:
                cache.unmark_loading(sub_path)
            if sub is None:
                # errores pendientes hasta que alguien lo importe
                cache.mark_failed(sub_path)
                package.fallidos[stem] = propios
                continue
            errors.extend(propios)
            cache.put(sub_path, sub)
        # unidad calificada ('IO.stdp'): dos paquetes con un submódulo homónimo
        # no comparten .phir. La caché guarda el objeto ya calificado.
        sub.unit = f"{package.alias}.{sub.alias}"
        package.subs[sub.alias] = sub
        # el submódulo es miembro del paquete: IO.print.foo
        package.values[sub.alias] = Symbol(
            name=sub.alias, kind=SymbolKind.IMPORT, ln=ln, col=col,
            members=sub.all_members(),
        )
        # hooks, dunders y casts suben juntos al padre: quien importa el
        # paquete los hereda sin nombrar el submódulo
        package.hooks.update(sub.hooks)
        package.dunders.update(sub.dunders)
        package.casts.update(sub.casts)

    return package


__all__ = ["load_package"]
