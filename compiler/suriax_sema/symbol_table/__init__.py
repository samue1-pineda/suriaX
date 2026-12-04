"""Tabla de símbolos de la Semántica: símbolos, scopes y registros por tipo."""

from __future__ import annotations

from .kinds import SymbolKind, ScopeKind
from .symbol import Symbol, TraitSig
from .scope import Scope
from .table import SymbolTable
from .debug import to_debug_dict

__all__ = ["SymbolKind", "ScopeKind", "Symbol", "Scope", "SymbolTable", "TraitSig", "to_debug_dict"]
