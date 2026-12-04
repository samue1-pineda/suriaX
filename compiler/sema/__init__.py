"""API pública de la fase Semántica: :func:`analyze` y la tabla de símbolos."""

from __future__ import annotations

from .hooks import HookKind
from .semantic import analyze
from .symbol_table import Scope, ScopeKind, Symbol, SymbolKind, SymbolTable

__all__ = ["analyze", "SymbolTable", "Scope", "ScopeKind", "Symbol", "SymbolKind", "HookKind"]
