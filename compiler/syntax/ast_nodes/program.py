"""La raíz: el programa entero."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List
from .base import ASTNode


@dataclass(slots=True)
class Program(ASTNode):
    """El archivo entero: sus items de nivel superior en orden."""

    items: List[ASTNode] = field(default_factory=list)
