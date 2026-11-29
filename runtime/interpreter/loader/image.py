"""La imagen del programa: la unidad principal y las de sus librerías."""

from __future__ import annotations

import os
from typing import Dict
from .module import HIRLoadError, load_module
from .unit import Unit


class Image:
    """main + librerías ligadas: lo que ejecuta el intérprete."""

    __slots__ = ("main", "units", "hooks", "casts", "dunders", "type_params")

    def __init__(self, main: Unit, units: Dict[str, Unit]) -> None:
        from ..hook.dispatch import (index_casts as _casts,
                                    index_dunders as _dunders,
                                    index_hooks as _hooks)
        self.main = main
        self.units = units  # alias -> Unit (main NO está: su alias es "")
        every = [main, *units.values()]
        self.hooks = _hooks(every)
        self.casts = _casts(every)
        # métodos de usuario (dunder fn) por (owner_type, nombre): x.__m__(...)
        self.dunders = _dunders(every)
        # los PARAMETROS DE TIPO de todas las unidades ('T', 'K'...). Un
        # HookRef cuyo dueño es uno de ellos viene de una COTA ('print(x)' con
        # 'T: Print'): no hay hook de 'T', se despacha con el tipo del valor.
        # Un parametro no choca con un tipo real de su archivo (la Semantica
        # lo rechaza), y el despacho estatico se intenta siempre antes.
        self.type_params = frozenset(
            name for unit in every for decl in unit.module.items
            for name in _type_params_of(decl))


def _type_params_of(decl):
    """Los parametros de tipo que declara un item del HIR (una funcion
    generica o un metodo de un '@impl' generico, un struct, un enum)."""
    which = decl.WhichOneof("node")
    if which == "function":
        return decl.function.type_params
    if which == "struct_decl":
        return decl.struct_decl.type_params
    if which == "enum_decl":
        return decl.enum_decl.type_params
    return ()


def load_image(main_path: str) -> Image:
    """Carga el ``.phir`` principal y TODAS sus unidades referenciadas.

    Cada ``LibraryRef.phir`` se resuelve RELATIVO al directorio del archivo
    que lo referencia; las unidades transitivas se cargan una sola vez
    (worklist con vistos por alias).
    """
    main = Unit("", main_path, load_module(main_path))
    units: Dict[str, Unit] = {}
    pending = [(main_path, ref) for ref in main.module.libraries]
    while pending:
        base_path, ref = pending.pop()
        if ref.alias in units:
            continue
        phir_path = os.path.join(os.path.dirname(os.path.abspath(base_path)),
                                 ref.phir)
        if not os.path.isfile(phir_path):
            raise HIRLoadError(
                f"la unidad '{ref.alias}' referencia '{ref.phir}' y no existe "
                f"junto a '{os.path.basename(base_path)}' — ¿se emitió con "
                "--emit-hir? (las unidades .phir viajan juntas)"
            )
        unit = Unit(ref.alias, phir_path, load_module(phir_path))
        units[ref.alias] = unit
        pending.extend((phir_path, sub) for sub in unit.module.libraries)
    return Image(main, units)
