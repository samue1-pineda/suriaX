"""Excepciones: throw y try/catch/finally."""

from __future__ import annotations

from dataclasses import dataclass, field
from compiler.syntax.types_ast import Type
from typing import List, Optional
from .base import ASTNode, Expression, Statement, TypeExpr
from .stmt_bindings import Block


@dataclass(slots=True)
class ThrowStmt(Statement):
    """``throw expression;``: propaga el valor hasta el ``catch`` más cercano, o aborta."""
    value: Expression


@dataclass(slots=True)
class CatchClause(ASTNode):
    """Una rama ``catch``: con tipo (``catch (Fallo e)``) atrapa solo ese tipo; sin él, cualquiera."""
    name: str
    block: Block
    type: Optional[TypeExpr] = None
    restype: Optional[Type] = None
    """``type`` ya resuelto (anotado por ``parser/typed_ast.py``); ``None`` en
    una rama sin tipo."""


@dataclass(slots=True)
class TryStmt(Statement):
    """``try block { catch "(" [type] IDENTIFIER ")" block } [ finally block ]``.

    Las ramas se prueban en orden; si ninguna encaja el valor sigue
    propagándose. ``finally_block`` corre al salir por cualquier camino.
    """
    try_block: Block
    catches: List[CatchClause] = field(default_factory=list)
    finally_block: Optional[Block] = None
