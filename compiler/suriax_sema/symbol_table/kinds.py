"""Las clases de símbolo y de ámbito."""

from __future__ import annotations

from enum import Enum, auto


class SymbolKind(Enum):
    FUNCTION = auto()
    STRUCT = auto()
    ENUM = auto()
    TYPE = auto()    # tipo nominal opaco declarado con 'type' (ast_nodes.TypeDecl)
    ENUM_ITEM = auto()
    PARAM = auto()
    VAR = auto()
    FIELD = auto()   # vive en Symbol.members del struct
    IMPORT = auto()
    HOOK = auto()    # método del vocabulario de hooks de un tipo
    DUNDER = auto()  # 'dunder fn' del usuario, indexado por (tipo, nombre)


class ScopeKind(Enum):
    GLOBAL = auto()
    FUNCTION = auto()
    BLOCK = auto()
