"""Sentencias de memoria: move y free."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional
from .base import Expression, Statement


@dataclass(slots=True)
class MoveStmt(Statement):
    target: Expression


@dataclass(slots=True)
class FreeStmt(Statement):
    target: Expression
    hook: Optional[Any] = None
    """``Symbol`` del ``__free__`` del tipo del target si existe (anotado
    por la Semantica en el mismo punto donde resuelve el simbolo del target)."""
