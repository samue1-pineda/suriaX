"""La tabla: el ámbito global y los registros de hooks, casts y dunders."""

from __future__ import annotations

from compiler.syntax.types_ast import Type
from typing import Dict, List, Optional, Tuple
from ..hooks import HookKind
from .kinds import ScopeKind
from .scope import Scope
from .symbol import Symbol, TraitSig


class SymbolTable:
    """El scope global, el árbol de scopes, los usos y los registros por tipo."""

    __slots__ = ("global_scope", "hooks", "casts", "dunders", "traits",
                 "scopes", "uses")

    def __init__(self) -> None:
        self.global_scope = Scope(kind=ScopeKind.GLOBAL)
        # todos los scopes en orden de creación (0 = global)
        self.scopes: List[Scope] = [self.global_scope]
        # id(Symbol) -> [(línea, columna), ...] de cada uso; lo llena quien
        # resuelve el nombre
        self.uses: Dict[int, List[Tuple[int, int]]] = {}
        # (dueño, HookKind, nombre) -> Symbol; __cast__ va en 'casts'
        self.hooks: Dict[Tuple[str, HookKind], Symbol] = {}
        # (tipo dueño, nombre) -> Symbol: cada tipo tiene su propio '__next__'
        self.dunders: Dict[Tuple[str, str], Symbol] = {}
        # nombre -> firmas requeridas
        self.traits: Dict[str, Tuple["TraitSig", ...]] = {}
        # (Type origen, Type destino) -> Symbol del __cast__: clave por par,
        # porque un tipo declara varias conversiones
        self.casts: Dict[Tuple[Type, Type], Symbol] = {}

    def register_hook(self, owner_type: str, kind: HookKind, symbol: Symbol,
                      *, name: Optional[str] = None) -> bool:
        """Registra un hook de ``owner_type``; ``False`` si la clave ya existe
        (el llamador reporta ``DuplicateHookError``).

        La clave es ``(dueño, kind, nombre)``; el nombre solo hace falta en
        ``EXTENDED`` y en el vocabulario fijo es ``""``.
        """
        key = (owner_type, kind, name or "")
        if key in self.hooks:
            return False
        self.hooks[key] = symbol
        return True

    def lookup_hook(self, owner_type: str, kind: HookKind,
                    *, name: Optional[str] = None) -> Optional[Symbol]:
        return self.hooks.get((owner_type, kind, name or ""))

    def register_cast(self, source: Type, target: Type, symbol: Symbol) -> bool:
        """Registra la conversión ``source -> target``; ``False`` si el par ya existe."""
        key = (source, target)
        if key in self.casts:
            return False
        self.casts[key] = symbol
        return True

    def lookup_cast(self, source: Optional[Type], target: Optional[Type]) -> Optional[Symbol]:
        if source is None or target is None:
            return None
        return self.casts.get((source, target))

    def register_dunder(self, owner_type: str, name: str, symbol: Symbol) -> bool:
        """Registra el dunder ``name`` (con guiones) de ``owner_type``; ``False`` si ya existe."""
        key = (owner_type, name)
        if key in self.dunders:
            return False
        self.dunders[key] = symbol
        return True

    def lookup_dunder(self, owner_type: Optional[str], name: str) -> Optional[Symbol]:
        if owner_type is None:
            return None
        return self.dunders.get((owner_type, name))
