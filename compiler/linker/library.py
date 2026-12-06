"""``LoadedLibrary``: una librería ya cargada (dato puro, sin I/O ni parseo)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple

if TYPE_CHECKING:  # pragma: no cover - solo para anotaciones
    from compiler.syntax.types_ast import Type
    from compiler.sema.hooks import HookKind
    from compiler.sema.symbol_table import Symbol


@dataclass(slots=True)
class LoadedLibrary:
    """Una ``.libsrx`` (o paquete) ya parseada y recolectada.

    ``alias`` es el nombre público (el de su ``#export``). ``unit`` es el
    nombre de la unidad HIR (el de su ``.phir``): ``alias`` para una librería
    suelta o el padre de un paquete, ``'<paquete>.<alias>'`` para un
    submódulo (``'IO.stdp'``).
    """
    alias: str
    path: str
    unit: str = ""  # '' -> se completa con 'alias' (ver __post_init__)
    # submódulos que existen pero no compilaron (por nombre de archivo) ->
    # sus errores, pendientes hasta que alguien los importe (ver
    # 'loading._reporta_fallido'). Lista vacía: ya se reportó.
    fallidos: Dict[str, List] = field(default_factory=dict)
    # exports por nombre: funciones (values) y structs/enums/type (types).
    values: Dict[str, "Symbol"] = field(default_factory=dict)
    types: Dict[str, "Symbol"] = field(default_factory=dict)
    # hooks de tipo (se fusionan en el consumidor)
    hooks: Dict[Tuple[str, "HookKind"], "Symbol"] = field(default_factory=dict)
    # __cast__: (origen, destino) -> Symbol, como SymbolTable.casts
    casts: Dict[Tuple["Type", "Type"], "Symbol"] = field(default_factory=dict)
    # 'dunder fn __x__': (owner_type, nombre) -> Symbol, como SymbolTable.dunders
    dunders: Dict[Tuple[str, str], "Symbol"] = field(default_factory=dict)
    # solo paquetes: submódulo -> LoadedLibrary
    subs: Dict[str, "LoadedLibrary"] = field(default_factory=dict)
    # nombres 'internal' (no exportados), solo para que el diagnóstico diga
    # "es internal" en vez de "no existe"
    internos: Dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        # solo 'packages.load_package' califica a sus submódulos
        if not self.unit:
            self.unit = self.alias

    def member(self, name: str) -> Optional["Symbol"]:
        sym = self.values.get(name)
        return sym if sym is not None else self.types.get(name)

    def all_members(self) -> Dict[str, "Symbol"]:
        merged = dict(self.types)
        merged.update(self.values)
        return merged


__all__ = ["LoadedLibrary"]
