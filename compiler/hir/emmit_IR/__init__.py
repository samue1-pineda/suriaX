"""Emisor del HIR: AST validado + ``SymbolTable`` -> mensaje ``Module`` (esquema 2).

No lanza por construcciones del programa: acumula ``HIRError`` y solo
devuelve bytes con cero errores. Diseño en ``docs/source/internals/hir.md``.
"""

from __future__ import annotations

from .kinds import _PROTO_TYPE_KIND_NAMES, _py_type_kinds, _py_symbol_kinds, _py_hook_kinds
from .emitter import _Emitter
from .api import SCHEMA_VERSION, build_module, module_to_text, serialize, emit, emit_text

__all__ = ["build_module", "serialize", "module_to_text", "emit", "emit_text", "SCHEMA_VERSION"]
