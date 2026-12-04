"""Control de flujo: if, while, match/case, return, break, continue."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Union
from .base import Expression, Statement
from .stmt_bindings import Block


@dataclass(slots=True)
class IfStmt(Statement):
    condition: Expression
    then_block: Block
    else_branch: Optional[Union[Block, "IfStmt"]] = None


@dataclass(slots=True)
class WhileStmt(Statement):
    condition: Expression
    body: Block


@dataclass(slots=True)
class CaseArm(Statement):
    """``case <expression> : (statement | block)``. El patron es una
    expresion: la gramatica de suriaX no define un lenguaje de patrones aparte."""
    pattern: Expression
    body: Statement
    binds: bool = False
    """El patron es un NOMBRE que LIGA el contenido del sujeto: ``case v`` en
    un ``match`` sobre un ``T?`` (``v`` es un ``T`` dentro de la rama y solo
    encaja si el sujeto no es null). Lo decide la Semantica: sintacticamente
    ``case v`` es la misma expresion que comparar con una variable ``v``."""


@dataclass(slots=True)
class MatchStmt(Statement):
    subject: Expression
    cases: List[CaseArm] = field(default_factory=list)


@dataclass(slots=True)
class ReturnStmt(Statement):
    value: Optional[Expression] = None
    transfers: bool = False
    """El valor devuelto POSEE recursos y se entrega al llamador, asi que el
    ambito que lo tenia deja de ser su dueno y no debe destruirlo.

    Lo decide la Semantica y no el runtime porque "posee recursos" es una
    pregunta sobre el TIPO. Que sea condicional importa: devolver un 'int'
    —o el campo entero de un receptor PRESTADO— no transfiere nada, y
    marcarlo invalidaria un valor ajeno."""


@dataclass(slots=True)
class BreakStmt(Statement):
    pass


@dataclass(slots=True)
class ContinueStmt(Statement):
    pass
