"""Un ámbito: dos espacios de nombres (tipos y valores) con su padre."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional
from .kinds import ScopeKind
from .symbol import Symbol


@dataclass(slots=True)
class Scope:
    """Un ámbito: namespaces de tipos y de valores, y su padre."""

    kind: ScopeKind
    parent: Optional["Scope"] = None
    types: Dict[str, Symbol] = field(default_factory=dict)
    values: Dict[str, Symbol] = field(default_factory=dict)
    # identidad (0 = global) y dueño ('main', un 'while'): solo para mostrar
    # el árbol de scopes, ninguna decisión semántica los usa
    sid: int = 0
    label: str = ""

    def define_type(self, symbol: Symbol, *, alias: Optional[str] = None) -> bool:
        """Registra en el namespace de tipos. ``False`` si el nombre ya
        existe en este scope (sombrear uno del padre no es colisión).

        ``alias`` registra el mismo símbolo bajo otra clave: un tipo de
        librería responde a ``Vector`` y a su canónico ``vector.Vector``.
        """
        clave = alias or symbol.name
        if clave in self.types:
            return False
        symbol.scope_id = self.sid
        self.types[clave] = symbol
        return True

    def define_value(self, symbol: Symbol) -> bool:
        """Igual que :meth:`define_type` para el namespace de valores."""
        if symbol.name in self.values:
            return False
        symbol.scope_id = self.sid
        self.values[symbol.name] = symbol
        return True

    def resolve_type(self, name: str) -> Optional[Symbol]:
        scope: Optional[Scope] = self
        while scope is not None:
            sym = scope.types.get(name)
            if sym is not None:
                return sym
            scope = scope.parent
        return None

    def resolve_value(self, name: str) -> Optional[Symbol]:
        scope: Optional[Scope] = self
        while scope is not None:
            sym = scope.values.get(name)
            if sym is not None:
                return sym
            scope = scope.parent
        return None
