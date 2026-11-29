"""Las tablas de nombres de los enums del esquema (tipos, símbolos, hooks)."""

from __future__ import annotations



# Nombre en hir.proto de un TypeKind de include/types_ast.py cuando no es
# el mismo (ver el comentario de FUNCTION_TYPE en el .proto).
_PROTO_TYPE_KIND_NAMES = {"FUNCTION": "FUNCTION_TYPE"}


def _py_type_kinds():
    from include.types_ast import TypeKind
    return TypeKind


def _py_symbol_kinds():
    from src.frontend.semantic.symbol_table import SymbolKind
    return SymbolKind


def _py_hook_kinds():
    from src.frontend.semantic.hooks import HookKind
    return HookKind
