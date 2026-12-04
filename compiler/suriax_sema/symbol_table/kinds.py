"""Las clases de símbolo y de ámbito."""

from __future__ import annotations

from enum import Enum, auto


class SymbolKind(Enum):
    FUNCTION = auto()
    STRUCT = auto()
    ENUM = auto()
    TYPE = auto()    # tipo nominal OPACO declarado con 'type' (ver ast_nodes.TypeDecl)
    ENUM_ITEM = auto()
    PARAM = auto()
    VAR = auto()
    FIELD = auto()   # campo de un struct (vive en Symbol.members del struct)
    IMPORT = auto()
    HOOK = auto()    # metodo del set FIJO reconocido como hook de un tipo (ver hooks.py)
    DUNDER = auto()  # metodo especial LIBRE del usuario ('dunder fn'), indexado por (tipo, nombre)


class ScopeKind(Enum):
    GLOBAL = auto()
    FUNCTION = auto()
    BLOCK = auto()
