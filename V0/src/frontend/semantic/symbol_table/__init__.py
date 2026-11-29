"""Tabla de símbolos: estructura central de la fase Semántica.

Sin lógica de análisis — solo la estructura y sus operaciones O(1) (por
nivel de scope) / O(profundidad de anidamiento) (resolución). Ver
``ARQUITECTURA.md`` secc. 6 para el diseño completo y su justificación.

Namespaces separados (``types`` vs ``values``) igual que C/C++: un
``struct Punto`` y una función/variable ``Punto`` no colisionan porque
viven en espacios distintos.

``SymbolKind.TYPE`` (``const type int8;``) vive en el namespace de TIPOS
junto a ``STRUCT``/``ENUM``, sin ``members``: es un tipo nominal opaco, sin
representación escrita en suriaX.
"""

# Este paquete reemplaza al modulo symbol_table.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .kinds import SymbolKind, ScopeKind
from .symbol import Symbol, TraitSig
from .scope import Scope
from .table import SymbolTable
from .debug import to_debug_dict

__all__ = ["SymbolKind", "ScopeKind", "Symbol", "Scope", "SymbolTable", "TraitSig", "to_debug_dict"]
