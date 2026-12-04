"""Las tablas de nombres de los enums del esquema (tipos, símbolos, hooks)."""

from __future__ import annotations


# 'FUNCTION' ya lo ocupa SymbolKind en el ámbito del paquete del .proto
_PROTO_TYPE_KIND_NAMES = {"FUNCTION": "FUNCTION_TYPE"}


def _py_type_kinds():
    from compiler.syntax.types_ast import TypeKind
    return TypeKind


def _py_symbol_kinds():
    from compiler.sema.symbol_table import SymbolKind
    return SymbolKind


def _py_hook_kinds():
    from compiler.sema.hooks import HookKind
    return HookKind
