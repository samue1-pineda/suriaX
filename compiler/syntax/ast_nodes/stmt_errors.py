"""Excepciones: throw y try/catch/finally."""

from __future__ import annotations

from dataclasses import dataclass, field
from compiler.syntax.types_ast import Type
from typing import List, Optional
from .base import ASTNode, Expression, Statement, TypeExpr
from .stmt_bindings import Block


@dataclass(slots=True)
class ThrowStmt(Statement):
    """``throw expression;`` -- inicia la propagacion de un error.

    El valor lanzado se propaga por la pila de llamadas hasta el ``catch``
    mas cercano (modelo de excepciones). Sin ``catch`` en el camino, aborta
    la ejecucion con un error de runtime."""
    value: Expression


@dataclass(slots=True)
class CatchClause(ASTNode):
    """Una rama ``catch``: a que valores atrapa y que hace con ellos.

    Con TIPO (``catch (Fallo e)``) atrapa solo los valores de ese tipo y liga
    ``e`` ya tipado; sin el (``catch (e)``) atrapa cualquiera y ``e`` es de
    tipo desconocido. La diferencia importa porque un valor capturado sin
    tipo hay que convertirlo a mano antes de poder usarlo para algo.
    """
    name: str
    block: Block
    type: Optional[TypeExpr] = None
    restype: Optional[Type] = None
    """``type`` ya resuelto (anotado por ``parser/typed_ast.py``); ``None`` en
    una rama sin tipo."""


@dataclass(slots=True)
class TryStmt(Statement):
    """``try block { catch "(" [type] IDENTIFIER ")" block } [ finally block ]``.

    Ejecuta ``try_block``; si algo lanzado (``throw``) se propaga por el, se
    prueban las ramas EN ORDEN y gana la primera cuyo tipo encaje. Si ninguna
    encaja, el valor sigue propagandose — que es lo que hace util filtrar por
    tipo: una rama que no sabe manejar un fallo no se lo queda.

    ``finally_block`` corre al salir por CUALQUIER camino: al terminar el
    ``try`` o su ``catch``, con un ``return``/``break``/``continue`` que lo
    atraviesa, o con una excepcion que nadie atrapo (que despues sigue su
    camino). Hace falta al menos un ``catch`` o el ``finally``.

    El binding de cada rama vive solo en el scope de SU bloque."""
    try_block: Block
    catches: List[CatchClause] = field(default_factory=list)
    finally_block: Optional[Block] = None
