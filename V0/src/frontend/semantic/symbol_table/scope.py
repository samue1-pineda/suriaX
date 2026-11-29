"""Un ámbito: dos espacios de nombres (tipos y valores) con su padre."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional
from .kinds import ScopeKind
from .symbol import Symbol


@dataclass(slots=True)
class Scope:
    kind: ScopeKind
    parent: Optional["Scope"] = None
    types: Dict[str, Symbol] = field(default_factory=dict)
    values: Dict[str, Symbol] = field(default_factory=dict)
    # IDENTIDAD del scope (0 = global) y de quién es ('main', el 'while' de
    # la línea 8...). No los usa ninguna decisión de la Semántica: existen
    # para poder ENSEÑAR la tabla de símbolos como lo que es —un árbol— en
    # vez de como la lista aplanada de su nivel global. El resolver ya crea
    # y destruye estos scopes; lo único nuevo es que quedan numerados.
    sid: int = 0
    label: str = ""

    def define_type(self, symbol: Symbol, *, alias: Optional[str] = None) -> bool:
        """Registra en el namespace de TIPOS de este scope. ``False`` si el
        nombre ya existe EN ESTE scope (un scope padre con el mismo nombre
        sí se puede *shadowear*, no es colisión).

        ``alias`` registra el MISMO símbolo bajo otra clave. Lo usa
        ``collect`` para que un tipo de librería responda tanto al nombre con
        el que se escribe dentro de ella (``Vector``) como al canónico que
        lleva su identidad (``vector.Vector``).
        """
        clave = alias or symbol.name
        if clave in self.types:
            return False
        symbol.scope_id = self.sid
        self.types[clave] = symbol
        return True

    def define_value(self, symbol: Symbol) -> bool:
        """Igual que :meth:`define_type` para el namespace de VALORES."""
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
