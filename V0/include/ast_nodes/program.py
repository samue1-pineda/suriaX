"""La raíz: el programa entero."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List
from .base import ASTNode


# ============================================================================
# raiz del programa
# ============================================================================

@dataclass(slots=True)
class Program(ASTNode):
    items: List[ASTNode] = field(default_factory=list)
